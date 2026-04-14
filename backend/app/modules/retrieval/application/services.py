from __future__ import annotations

from time import perf_counter

from app.core.logging import get_logger
from app.db.repositories.chunk_repository import ChunkRepository
from app.db.repositories.retrieval_log_repository import RetrievalLogRepository
from app.libs.doc_models import RetrievalCandidate, RetrievalResult
from app.modules.config_center.interfaces.config_resolver import ConfigResolver
from app.modules.ingestion.infrastructure.provider_registry import ProviderRegistry
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter
from app.modules.ingestion.interfaces.vector_store import VectorStoreAdapter
from app.modules.retrieval.domain.candidate_merge import (
    chunk_table_lookup_id,
    merge_by_logical_chunk_max_score,
)
from app.modules.retrieval.domain.models import (
    RetrievalPipelineContext,
    RetrievalRequest,
    RetrievalResponse,
)
from app.modules.retrieval.interfaces.context_compressor import ContextCompressorAdapter
from app.modules.retrieval.interfaces.query_rewriter import QueryRewriterAdapter
from app.modules.retrieval.interfaces.reranker import RerankerAdapter


logger = get_logger(__name__)


class RetrievalApplicationService:
    def __init__(
        self,
        config_resolver: ConfigResolver,
        embedder_registry: ProviderRegistry[EmbeddingAdapter],
        vector_store_registry: ProviderRegistry[VectorStoreAdapter],
        query_rewriter_registry: ProviderRegistry[QueryRewriterAdapter],
        reranker_registry: ProviderRegistry[RerankerAdapter],
        context_compressor_registry: ProviderRegistry[ContextCompressorAdapter],
        chunk_repository: ChunkRepository,
        retrieval_log_repository: RetrievalLogRepository | None = None,
    ) -> None:
        self._config_resolver = config_resolver
        self._embedder_registry = embedder_registry
        self._vector_store_registry = vector_store_registry
        self._query_rewriter_registry = query_rewriter_registry
        self._reranker_registry = reranker_registry
        self._context_compressor_registry = context_compressor_registry
        self._chunk_repository = chunk_repository
        self._retrieval_log_repository = retrieval_log_repository

    async def retrieve(self, request: RetrievalRequest) -> RetrievalResponse:
        t0 = perf_counter()
        timings_ms: dict[str, float] = {}

        t_cfg = perf_counter()
        pipeline = await self._config_resolver.resolve_pipeline(
            tenant_id=request.tenant_id,
            kb_id=request.kb_id,
        )
        timings_ms["resolve_config_ms"] = round((perf_counter() - t_cfg) * 1000, 2)

        context = RetrievalPipelineContext(
            tenant_id=request.tenant_id,
            kb_id=request.kb_id,
            request=request,
            pipeline=pipeline,
        )

        query_text = context.request.query
        ret_params = context.pipeline.retrieval.parameters
        query_rewriter = self._query_rewriter_registry.get(str(ret_params.get("query_rewriter", "noop")))
        reranker = self._reranker_registry.get(context.pipeline.rerank.provider)
        compressor = self._context_compressor_registry.get(str(ret_params.get("context_compressor", "noop")))
        embedder = self._embedder_registry.get(context.pipeline.embedding.provider)
        vector_store = self._vector_store_registry.get(context.pipeline.indexing.provider)

        rewritten_queries: list[str] | None = None
        if context.pipeline.retrieval.enabled:
            t_rw = perf_counter()
            sub_queries = await query_rewriter.rewrite_queries(
                query_text=query_text,
                config=ret_params,
            )
            sub_queries = [s.strip() for s in sub_queries if s and str(s).strip()]
            if not sub_queries:
                sub_queries = [query_text.strip() if query_text.strip() else query_text]
            rewritten_queries = sub_queries if len(sub_queries) > 1 else None
            query_text = " | ".join(sub_queries)
            timings_ms["rewrite_ms"] = round((perf_counter() - t_rw) * 1000, 2)
        else:
            sub_queries = [query_text.strip() if query_text.strip() else query_text]

        per_top = int(ret_params.get("multi_query_per_top_k") or 0)
        if per_top <= 0:
            per_top = max(request.top_k * 2, 10)
        per_top = min(200, per_top)

        merged_raw: list[RetrievalCandidate] = []
        emb_ms_total = 0.0
        search_ms_total = 0.0
        for sq in sub_queries:
            t_e0 = perf_counter()
            embedding_batch = await embedder.embed(
                [sq],
                config=context.pipeline.embedding.parameters,
                task_type="query",
            )
            emb_ms_total += (perf_counter() - t_e0) * 1000
            t_s0 = perf_counter()
            part = await vector_store.search(
                query_vector=embedding_batch.vectors[0],
                search_config={
                    **context.pipeline.indexing.parameters,
                    **ret_params,
                    "tenant_id": request.tenant_id,
                    "kb_id": request.kb_id,
                    "filters": request.filters,
                    "top_k": per_top,
                },
            )
            search_ms_total += (perf_counter() - t_s0) * 1000
            merged_raw.extend(part)
        timings_ms["embed_ms"] = round(emb_ms_total, 2)
        timings_ms["search_ms"] = round(search_ms_total, 2)

        candidates = merge_by_logical_chunk_max_score(merged_raw)
        thr = float(ret_params.get("score_threshold") or 0.0)
        if thr > 0:
            candidates = [c for c in candidates if c.score >= thr]
        cap = max(request.top_k * 4, len(sub_queries) * request.top_k, 20)
        candidates = candidates[:cap]

        if request.expand_neighbor_chunks > 0 and candidates:
            t_exp = perf_counter()
            candidates = await self._expand_candidate_neighbors(
                candidates,
                radius=request.expand_neighbor_chunks,
            )
            timings_ms["expand_context_ms"] = round((perf_counter() - t_exp) * 1000, 2)

        if context.pipeline.rerank.enabled:
            t_rr = perf_counter()
            candidates = await reranker.rerank(
                query=query_text,
                candidates=candidates,
                config=context.pipeline.rerank.parameters,
            )
            timings_ms["rerank_ms"] = round((perf_counter() - t_rr) * 1000, 2)

        if context.pipeline.rerank.enabled and str(ret_params.get("context_compressor", "noop")) != "noop":
            t_cp = perf_counter()
            candidates = await compressor.compress(
                query=query_text,
                candidates=candidates,
                config=ret_params,
            )
            timings_ms["compress_ms"] = round((perf_counter() - t_cp) * 1000, 2)

        total_ms = round((perf_counter() - t0) * 1000, 2)
        timings_ms["total_ms"] = total_ms

        logger.info(
            "retrieval tenant_id=%s kb_id=%s top_k=%s total_ms=%s resolve_ms=%s embed_ms=%s search_ms=%s candidate_count=%s",
            request.tenant_id,
            request.kb_id,
            request.top_k,
            total_ms,
            timings_ms.get("resolve_config_ms"),
            timings_ms.get("embed_ms"),
            timings_ms.get("search_ms"),
            len(candidates),
        )

        response = RetrievalResponse(
            result=RetrievalResult(
                query=request.query,
                rewritten_query=query_text if query_text != request.query else None,
                rewritten_queries=rewritten_queries,
                candidates=candidates,
            )
        )
        if self._retrieval_log_repository is not None:
            payload = response.result.model_dump()
            payload["_trace"] = {"timings_ms": timings_ms}
            await self._retrieval_log_repository.create(
                tenant_id=request.tenant_id,
                kb_id=request.kb_id,
                query_text=request.query,
                top_k=request.top_k,
                result_payload=payload,
                latency_ms=int(total_ms),
            )
        return response

    async def _expand_candidate_neighbors(
        self,
        candidates: list[RetrievalCandidate],
        *,
        radius: int,
    ) -> list[RetrievalCandidate]:
        """用 chunk 表中的 ordinal 将前后相邻块拼入 text，便于同一段落标题下的正文一起展示。"""
        out: list[RetrievalCandidate] = []
        for c in candidates:
            row = await self._chunk_repository.get(chunk_table_lookup_id(c))
            if row is None:
                out.append(c)
                continue
            neighbors = await self._chunk_repository.list_ordinal_window(
                document_id=row.document_id,
                center_ordinal=row.ordinal,
                radius=radius,
            )
            merged = "\n\n".join(x.content for x in neighbors)
            meta = {
                **c.metadata,
                "context_expanded": True,
                "neighbor_chunk_count": len(neighbors),
            }
            out.append(c.model_copy(update={"text": merged, "metadata": meta}))
        return out
