from __future__ import annotations

from time import perf_counter

from app.core.logging import get_logger
from app.db.repositories.chunk_repository import ChunkRepository
from app.db.repositories.config_repository import ConfigInstanceRepository
from app.db.repositories.document_repository import DocumentRepository
from app.libs.doc_models import ChunkDocument, ParsedBlock, ParsedDocument, ParsedMetadata
from app.modules.config_center.infrastructure.default_config_resolver import DefaultConfigResolver
from app.modules.ingestion.infrastructure.provider_registry import ProviderRegistry
from app.modules.ingestion.interfaces.chunker import ChunkerAdapter
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter
from app.modules.ingestion.interfaces.vector_store import VectorStoreAdapter


logger = get_logger(__name__)


def _tri_embed_texts(chunk: ChunkDocument) -> tuple[str, str, str]:
    """title / body / summary 三路嵌入输入：正文仍存完整 text 供展示。"""
    text = (chunk.text or "").strip()
    if chunk.metadata.heading_path:
        title = " ".join(chunk.metadata.heading_path)[:400]
    else:
        line = text.split("\n", 1)[0].strip() if text else ""
        title = (line[:400]) if line else text[:200]
    body = text
    summary = text[: min(700, len(text))]
    return title, body, summary


def _expand_multi_vector_rows(chunks: list[ChunkDocument]) -> tuple[list[ChunkDocument], list[str]]:
    out_chunks: list[ChunkDocument] = []
    texts: list[str] = []
    for c in chunks:
        t, b, s = _tri_embed_texts(c)
        for role, tx in (("title", t), ("body", b), ("summary", s)):
            cid = f"{c.chunk_id}::mv:{role}"
            md = c.metadata.model_copy(
                update={
                    "attributes": {
                        **c.metadata.attributes,
                        "logical_chunk_id": c.chunk_id,
                        "vector_role": role,
                    }
                }
            )
            out_chunks.append(
                ChunkDocument(
                    tenant_id=c.tenant_id,
                    kb_id=c.kb_id,
                    document_id=c.document_id,
                    chunk_id=cid,
                    ordinal=c.ordinal,
                    text=c.text,
                    metadata=md,
                )
            )
            texts.append(tx)
    return out_chunks, texts


class DocumentIndexService:
    """将 document.draft_content 切块、向量化并写入配置的向量库（pgvector / Milvus 等，人工触发）。"""

    def __init__(
        self,
        *,
        config_repository: ConfigInstanceRepository,
        document_repository: DocumentRepository,
        chunk_repository: ChunkRepository,
        chunker_registry: ProviderRegistry[ChunkerAdapter],
        embedder_registry: ProviderRegistry[EmbeddingAdapter],
        vector_store_registry: ProviderRegistry[VectorStoreAdapter],
    ) -> None:
        self._config_resolver = DefaultConfigResolver(config_repository)
        self._document_repository = document_repository
        self._chunk_repository = chunk_repository
        self._chunker_registry = chunker_registry
        self._embedder_registry = embedder_registry
        self._vector_store_registry = vector_store_registry

    async def sync_to_vector(self, document_id: str) -> dict[str, object]:
        doc = await self._document_repository.get(document_id)
        if doc is None:
            raise ValueError(f"文档 '{document_id}' 不存在")
        if not doc.draft_content:
            raise ValueError("文档尚无解析正文，请先完成解析任务")

        pipeline = await self._config_resolver.resolve_pipeline(doc.tenant_id, doc.kb_id)
        chunker = self._chunker_registry.get(pipeline.chunking.provider)
        embedder = self._embedder_registry.get(pipeline.embedding.provider)
        vector_store = self._vector_store_registry.get(pipeline.indexing.provider)

        parsed = self._draft_to_parsed(doc.tenant_id, doc.kb_id, doc.id, doc.draft_content)

        t0 = perf_counter()
        chunks = await chunker.chunk(parsed, pipeline.chunking.parameters)
        await self._chunk_repository.replace_for_document(
            tenant_id=doc.tenant_id,
            kb_id=doc.kb_id,
            document_id=doc.id,
            chunks=chunks,
        )

        multi = bool(pipeline.indexing.parameters.get("multi_vector_enabled"))
        if multi:
            upsert_chunks, embed_texts = _expand_multi_vector_rows(chunks)
            embedding_batch = await embedder.embed(
                embed_texts,
                config=pipeline.embedding.parameters,
                task_type="passage",
            )
        else:
            upsert_chunks = chunks
            embedding_batch = await embedder.embed(
                [c.text for c in chunks],
                config=pipeline.embedding.parameters,
                task_type="passage",
            )
        index_config = {
            **pipeline.indexing.parameters,
            "tenant_id": doc.tenant_id,
            "kb_id": doc.kb_id,
            "dimension": embedding_batch.dimension,
        }
        await vector_store.create_index(index_config)
        await vector_store.delete({"document_id": doc.id}, index_config)
        await vector_store.upsert(upsert_chunks, embedding_batch.vectors, index_config)

        await self._document_repository.mark_indexed(document_id)
        ms = round((perf_counter() - t0) * 1000, 2)
        logger.info(
            "vector sync done document_id=%s chunk_count=%s vector_rows=%s duration_ms=%s",
            document_id,
            len(chunks),
            len(upsert_chunks),
            ms,
        )
        return {
            "document_id": document_id,
            "chunk_count": len(chunks),
            "vector_row_count": len(upsert_chunks),
            "embedding_dimension": embedding_batch.dimension,
            "duration_ms": ms,
        }

    async def purge_document_vectors(self, document_id: str) -> None:
        """从向量库中删除某文档的全部向量行（用于删库前清理；表不存在等情况会记录告警并忽略）。"""
        doc = await self._document_repository.get(document_id)
        if doc is None:
            return
        try:
            pipeline = await self._config_resolver.resolve_pipeline(doc.tenant_id, doc.kb_id)
            vector_store = self._vector_store_registry.get(pipeline.indexing.provider)
            index_config = {
                **pipeline.indexing.parameters,
                "tenant_id": doc.tenant_id,
                "kb_id": doc.kb_id,
            }
            await vector_store.delete({"document_id": doc.id}, index_config)
            logger.info("purged vectors for document_id=%s", document_id)
        except Exception:
            logger.warning(
                "purge_document_vectors failed document_id=%s",
                document_id,
                exc_info=True,
            )

    @staticmethod
    def _draft_to_parsed(tenant_id: str, kb_id: str, document_id: str, draft: dict) -> ParsedDocument:
        meta = draft.get("metadata") or {}
        blocks_raw = draft.get("blocks") or []
        if not blocks_raw:
            raise ValueError("draft_content.blocks 不能为空")
        return ParsedDocument(
            tenant_id=tenant_id,
            kb_id=kb_id,
            document_id=document_id,
            metadata=ParsedMetadata.model_validate(meta),
            blocks=[ParsedBlock.model_validate(b) for b in blocks_raw],
        )
