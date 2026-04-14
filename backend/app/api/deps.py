from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import PyJWTError, decode_access_token
from app.db.models.user import User
from app.db.repositories.chunk_repository import ChunkRepository
from app.db.repositories.config_repository import ConfigInstanceRepository
from app.db.repositories.document_library_repository import DocumentLibraryRepository
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.ingestion_task_repository import IngestionTaskRepository
from app.db.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.db.repositories.tenant_repository import TenantRepository
from app.db.repositories.rag_model_preset_repository import RagModelPresetRepository
from app.db.repositories.rag_system_prompt_repository import RagSystemPromptRepository
from app.db.repositories.user_repository import UserRepository
from app.db.repositories.retrieval_log_repository import RetrievalLogRepository
from app.db.session import get_db_session
from app.modules.config_center.application.config_admin_service import ConfigAdminService
from app.modules.config_center.application.services import ConfigQueryService
from app.modules.config_center.infrastructure.default_config_resolver import DefaultConfigResolver
from app.modules.ingestion.infrastructure.chunker_adapters.length_chunker import LengthChunkerAdapter
from app.modules.ingestion.infrastructure.embedding_adapters.bge_embedding_adapter import (
    BGEEmbeddingAdapter,
)
from app.modules.ingestion.infrastructure.embedding_adapters.hash_embedding_adapter import HashEmbeddingAdapter
from app.modules.ingestion.infrastructure.embedding_adapters.openai_embedding_adapter import (
    OpenAIEmbeddingAdapter,
)
from app.modules.ingestion.infrastructure.parser_adapters.docling_adapter import DoclingParserAdapter
from app.modules.ingestion.infrastructure.parser_adapters.plaintext_parser import PlaintextParserAdapter
from app.modules.ingestion.infrastructure.provider_registry import ProviderRegistry
from app.modules.ingestion.infrastructure.vector_store_adapters.milvus_adapter import MilvusAdapter
from app.modules.ingestion.infrastructure.vector_store_adapters.pgvector_adapter import PgvectorAdapter
from app.modules.ingestion.application.document_index_service import DocumentIndexService
from app.modules.ingestion.application.services import IngestionApplicationService
from app.modules.ingestion.interfaces.chunker import ChunkerAdapter
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter
from app.modules.ingestion.interfaces.parser import DocumentParserAdapter
from app.modules.ingestion.interfaces.vector_store import VectorStoreAdapter
from app.modules.ingestion.infrastructure.celery_dispatcher import CeleryIngestionTaskDispatcher
from app.modules.chat.application.workflow import ChatWorkflowService
from app.modules.retrieval.application.services import RetrievalApplicationService
from app.modules.retrieval.infrastructure.context_compressor_adapters.llm_context_compressor import (
    LlmContextCompressorAdapter,
)
from app.modules.retrieval.infrastructure.context_compressor_adapters.noop_context_compressor import (
    NoopContextCompressorAdapter,
)
from app.modules.retrieval.infrastructure.query_rewriter_adapters.llm_multi_query_rewriter import (
    LlmMultiQueryRewriterAdapter,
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


async def get_session() -> AsyncIterator[AsyncSession]:
    async for session in get_db_session():
        yield session


def get_user_repository(session: AsyncSession = Depends(get_session)) -> UserRepository:
    return UserRepository(session)


def get_rag_model_preset_repository(session: AsyncSession = Depends(get_session)) -> RagModelPresetRepository:
    return RagModelPresetRepository(session)


def get_rag_system_prompt_repository(session: AsyncSession = Depends(get_session)) -> RagSystemPromptRepository:
    return RagSystemPromptRepository(session)


_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    repo: UserRepository = Depends(get_user_repository),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="未登录或令牌无效")
    try:
        payload = decode_access_token(credentials.credentials)
    except PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="令牌无效或已过期") from None
    user = await repo.get_by_username(payload["sub"])
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在或已禁用")
    return user


async def get_admin_user(current: User = Depends(get_current_user)) -> User:
    if current.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="需要系统管理员权限")
    return current


def get_config_repository(
    session: AsyncSession = Depends(get_session),
) -> ConfigInstanceRepository:
    return ConfigInstanceRepository(session)


def get_tenant_repository(session: AsyncSession = Depends(get_session)) -> TenantRepository:
    return TenantRepository(session)


def get_knowledge_base_repository(
    session: AsyncSession = Depends(get_session),
) -> KnowledgeBaseRepository:
    return KnowledgeBaseRepository(session)


def get_config_query_service(
    repository: ConfigInstanceRepository = Depends(get_config_repository),
) -> ConfigQueryService:
    resolver = DefaultConfigResolver(repository)
    return ConfigQueryService(resolver)


def get_config_admin_service(
    repository: ConfigInstanceRepository = Depends(get_config_repository),
) -> ConfigAdminService:
    return ConfigAdminService(repository)


def get_document_repository(
    session: AsyncSession = Depends(get_session),
) -> DocumentRepository:
    return DocumentRepository(session)


def get_document_library_repository(
    session: AsyncSession = Depends(get_session),
) -> DocumentLibraryRepository:
    return DocumentLibraryRepository(session)


def get_chunk_repository(
    session: AsyncSession = Depends(get_session),
) -> ChunkRepository:
    return ChunkRepository(session)


def get_ingestion_task_repository(
    session: AsyncSession = Depends(get_session),
) -> IngestionTaskRepository:
    return IngestionTaskRepository(session)


def get_retrieval_log_repository(
    session: AsyncSession = Depends(get_session),
) -> RetrievalLogRepository:
    return RetrievalLogRepository(session)


def get_parser_registry() -> ProviderRegistry[DocumentParserAdapter]:
    return ProviderRegistry(
        {
            "docling": DoclingParserAdapter(),
            "plaintext": PlaintextParserAdapter(),
        }
    )


def get_chunker_registry() -> ProviderRegistry[ChunkerAdapter]:
    return ProviderRegistry({"length": LengthChunkerAdapter()})


def get_embedder_registry() -> ProviderRegistry[EmbeddingAdapter]:
    return ProviderRegistry(
        {
            "bge": BGEEmbeddingAdapter(),
            "openai": OpenAIEmbeddingAdapter(),
            "hash": HashEmbeddingAdapter(),
        }
    )


def get_vector_store_registry(
    session: AsyncSession = Depends(get_session),
) -> ProviderRegistry[VectorStoreAdapter]:
    return ProviderRegistry(
        {
            "pgvector": PgvectorAdapter(session),
            "milvus": MilvusAdapter(),
        }
    )


def get_query_rewriter_registry() -> ProviderRegistry[QueryRewriterAdapter]:
    return ProviderRegistry(
        {
            "noop": NoopQueryRewriterAdapter(),
            "llm_multi": LlmMultiQueryRewriterAdapter(),
        }
    )


def get_context_compressor_registry() -> ProviderRegistry[ContextCompressorAdapter]:
    return ProviderRegistry(
        {
            "noop": NoopContextCompressorAdapter(),
            "llm": LlmContextCompressorAdapter(),
        }
    )


def get_reranker_registry() -> ProviderRegistry[RerankerAdapter]:
    return ProviderRegistry({"noop": NoopRerankerAdapter()})


def get_document_index_service(
    session: AsyncSession = Depends(get_session),
    config_repository: ConfigInstanceRepository = Depends(get_config_repository),
    chunker_registry: ProviderRegistry[ChunkerAdapter] = Depends(get_chunker_registry),
    embedder_registry: ProviderRegistry[EmbeddingAdapter] = Depends(get_embedder_registry),
    vector_store_registry: ProviderRegistry[VectorStoreAdapter] = Depends(get_vector_store_registry),
) -> DocumentIndexService:
    return DocumentIndexService(
        config_repository=config_repository,
        document_repository=DocumentRepository(session),
        chunk_repository=ChunkRepository(session),
        chunker_registry=chunker_registry,
        embedder_registry=embedder_registry,
        vector_store_registry=vector_store_registry,
    )


def get_ingestion_service(
    session: AsyncSession = Depends(get_session),
    config_repository: ConfigInstanceRepository = Depends(get_config_repository),
    document_repository: DocumentRepository = Depends(get_document_repository),
    task_repository: IngestionTaskRepository = Depends(get_ingestion_task_repository),
    document_library_repository: DocumentLibraryRepository = Depends(get_document_library_repository),
) -> IngestionApplicationService:
    resolver = DefaultConfigResolver(config_repository)
    dispatcher = CeleryIngestionTaskDispatcher()
    return IngestionApplicationService(
        config_resolver=resolver,
        task_dispatcher=dispatcher,
        document_store=document_repository,
        ingestion_task_store=task_repository,
        document_library_repository=document_library_repository,
        session=session,
    )


def get_retrieval_service(
    session: AsyncSession = Depends(get_session),
    config_repository: ConfigInstanceRepository = Depends(get_config_repository),
    retrieval_log_repository: RetrievalLogRepository = Depends(get_retrieval_log_repository),
    embedder_registry: ProviderRegistry[EmbeddingAdapter] = Depends(get_embedder_registry),
    vector_store_registry: ProviderRegistry[VectorStoreAdapter] = Depends(get_vector_store_registry),
    query_rewriter_registry: ProviderRegistry[QueryRewriterAdapter] = Depends(get_query_rewriter_registry),
    reranker_registry: ProviderRegistry[RerankerAdapter] = Depends(get_reranker_registry),
    context_compressor_registry: ProviderRegistry[ContextCompressorAdapter] = Depends(get_context_compressor_registry),
) -> RetrievalApplicationService:
    resolver = DefaultConfigResolver(config_repository)
    return RetrievalApplicationService(
        config_resolver=resolver,
        embedder_registry=embedder_registry,
        vector_store_registry=vector_store_registry,
        query_rewriter_registry=query_rewriter_registry,
        reranker_registry=reranker_registry,
        context_compressor_registry=context_compressor_registry,
        chunk_repository=ChunkRepository(session),
        retrieval_log_repository=retrieval_log_repository,
    )


def get_chat_workflow_service(
    retrieval: RetrievalApplicationService = Depends(get_retrieval_service),
) -> ChatWorkflowService:
    return ChatWorkflowService(retrieval)
