from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))
from uuid import uuid4

from app.db.bootstrap import ensure_database_schema, upgrade_database_to_head
from app.db.models.knowledge_base import KnowledgeBase
from app.db.models.tenant import Tenant
from app.db.repositories.chunk_repository import ChunkRepository
from app.db.repositories.config_repository import ConfigInstanceRepository
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.ingestion_task_repository import IngestionTaskRepository
from app.db.repositories.retrieval_log_repository import RetrievalLogRepository
from app.db.session import SessionLocal, prepare_session
from app.modules.ingestion.application.document_index_service import DocumentIndexService
from app.modules.ingestion.application.executor import IngestionPipelineExecutor
from app.modules.ingestion.infrastructure.chunker_adapters.length_chunker import LengthChunkerAdapter
from app.modules.ingestion.infrastructure.embedding_adapters.bge_embedding_adapter import (
    BGEEmbeddingAdapter,
)
from app.modules.ingestion.infrastructure.embedding_adapters.hash_embedding_adapter import (
    HashEmbeddingAdapter,
)
from app.modules.ingestion.infrastructure.embedding_adapters.openai_embedding_adapter import (
    OpenAIEmbeddingAdapter,
)
from app.modules.ingestion.infrastructure.parser_adapters.docling_adapter import (
    DoclingParserAdapter,
)
from app.modules.ingestion.infrastructure.parser_adapters.plaintext_parser import (
    PlaintextParserAdapter,
)
from app.modules.ingestion.infrastructure.provider_registry import ProviderRegistry
from app.modules.ingestion.infrastructure.vector_store_adapters.pgvector_adapter import (
    PgvectorAdapter,
)
from app.modules.ingestion.interfaces.chunker import ChunkerAdapter
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter
from app.modules.ingestion.interfaces.parser import DocumentParserAdapter
from app.modules.ingestion.interfaces.vector_store import VectorStoreAdapter
from app.modules.retrieval.application.services import RetrievalApplicationService
from app.modules.retrieval.domain.models import RetrievalRequest
from app.modules.retrieval.infrastructure.context_compressor_adapters.noop_context_compressor import (
    NoopContextCompressorAdapter,
)
from app.modules.retrieval.infrastructure.query_rewriter_adapters.noop_query_rewriter import (
    NoopQueryRewriterAdapter,
)
from app.modules.retrieval.infrastructure.reranker_adapters.noop_reranker import (
    NoopRerankerAdapter,
)
from app.modules.retrieval.interfaces.context_compressor import ContextCompressorAdapter
from app.modules.retrieval.interfaces.query_rewriter import QueryRewriterAdapter
from app.modules.retrieval.interfaces.reranker import RerankerAdapter
from app.modules.config_center.infrastructure.default_config_resolver import DefaultConfigResolver


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a local end-to-end RAG smoke test (Docling → chunk → BGE → pgvector → retrieval).",
        epilog="启动时会自动执行 Alembic upgrade head（与 .env / 环境变量中同一套 Postgres 连接）。",
    )
    parser.add_argument(
        "--source",
        type=Path,
        help="Optional source document path. Defaults to a generated HTML sample.",
    )
    parser.add_argument(
        "--query",
        default="违约责任是什么？",
        help="Query used for retrieval validation.",
    )
    return parser.parse_args()


def ensure_sample_source(source: Path | None) -> Path:
    if source:
        return source.resolve()

    sample = Path("/tmp/rag_platform_smoke_sample.html")
    sample.write_text(
        """
        <html>
          <body>
            <h1>软件服务合同</h1>
            <p>甲方应在验收通过后五个工作日内完成付款。</p>
            <p>若任一方严重违约，守约方有权解除合同并要求赔偿实际损失。</p>
            <p>本合同适用中华人民共和国法律。</p>
          </body>
        </html>
        """,
        encoding="utf-8",
    )
    return sample


async def run_smoke(source_path: Path, query: str) -> dict[str, object]:
    await ensure_database_schema()
    await asyncio.to_thread(upgrade_database_to_head)

    async with SessionLocal() as session:
        await prepare_session(session)

        tenant = Tenant(name=f"smoke-tenant-{uuid4().hex[:8]}", status="ACTIVE")
        session.add(tenant)
        await session.flush()

        kb = KnowledgeBase(
            tenant_id=tenant.id,
            name=f"smoke-kb-{uuid4().hex[:8]}",
            description="End-to-end smoke test knowledge base",
            status="ACTIVE",
        )
        session.add(kb)
        await session.flush()

        document_repo = DocumentRepository(session)
        task_repo = IngestionTaskRepository(session)
        config_repo = ConfigInstanceRepository(session)
        chunk_repo = ChunkRepository(session)
        retrieval_log_repo = RetrievalLogRepository(session)

        document = await document_repo.create(
            tenant_id=tenant.id,
            kb_id=kb.id,
            source_uri=str(source_path),
            filename=source_path.name,
            mime_type=_mime_type_for(source_path),
            status="PENDING",
        )
        task = await task_repo.create(
            tenant_id=tenant.id,
            kb_id=kb.id,
            document_id=document.id,
            payload={
                "source_uri": str(source_path),
                "filename": source_path.name,
                "mime_type": _mime_type_for(source_path),
                "metadata": {},
            },
            status="PENDING",
        )

        parser_registry = ProviderRegistry[DocumentParserAdapter](
            {
                "docling": DoclingParserAdapter(),
                "plaintext": PlaintextParserAdapter(),
            }
        )
        chunker_registry = ProviderRegistry[ChunkerAdapter]({"length": LengthChunkerAdapter()})
        embedder_registry = ProviderRegistry[EmbeddingAdapter](
            {
                "bge": BGEEmbeddingAdapter(),
                "openai": OpenAIEmbeddingAdapter(),
                "hash": HashEmbeddingAdapter(),
            }
        )
        vector_store_registry = ProviderRegistry[VectorStoreAdapter](
            {"pgvector": PgvectorAdapter(session)}
        )

        executor = IngestionPipelineExecutor(
            config_repository=config_repo,
            document_repository=document_repo,
            task_repository=task_repo,
            parser_registry=parser_registry,
        )
        ingestion_result = await executor.execute(task.id)

        index_service = DocumentIndexService(
            config_repository=config_repo,
            document_repository=document_repo,
            chunk_repository=chunk_repo,
            chunker_registry=chunker_registry,
            embedder_registry=embedder_registry,
            vector_store_registry=vector_store_registry,
        )
        vector_sync_result = await index_service.sync_to_vector(document.id)

        retrieval_service = RetrievalApplicationService(
            config_resolver=DefaultConfigResolver(config_repo),
            embedder_registry=embedder_registry,
            vector_store_registry=vector_store_registry,
            query_rewriter_registry=ProviderRegistry[QueryRewriterAdapter](
                {"noop": NoopQueryRewriterAdapter()}
            ),
            reranker_registry=ProviderRegistry[RerankerAdapter](
                {"noop": NoopRerankerAdapter()}
            ),
            context_compressor_registry=ProviderRegistry[ContextCompressorAdapter](
                {"noop": NoopContextCompressorAdapter()}
            ),
            chunk_repository=chunk_repo,
            retrieval_log_repository=retrieval_log_repo,
        )
        retrieval_response = await retrieval_service.retrieve(
            RetrievalRequest(
                tenant_id=tenant.id,
                kb_id=kb.id,
                query=query,
                top_k=3,
            )
        )

        await session.commit()

        top_candidate = (
            retrieval_response.result.candidates[0].model_dump()
            if retrieval_response.result.candidates
            else None
        )
        return {
            "tenant_id": tenant.id,
            "kb_id": kb.id,
            "document_id": document.id,
            "task_id": task.id,
            "source": str(source_path),
            "ingestion": ingestion_result,
            "vector_sync": vector_sync_result,
            "retrieval_candidate_count": len(retrieval_response.result.candidates),
            "top_candidate": top_candidate,
        }


def _mime_type_for(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix in {".html", ".htm"}:
        return "text/html"
    if suffix == ".pdf":
        return "application/pdf"
    if suffix == ".docx":
        return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if suffix in {".md", ".txt"}:
        return "text/plain"
    return "application/octet-stream"


def main() -> None:
    args = parse_args()
    source_path = ensure_sample_source(args.source)
    result = asyncio.run(run_smoke(source_path=source_path, query=args.query))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
