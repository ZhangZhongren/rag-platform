from __future__ import annotations

from abc import ABC, abstractmethod

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.config_center.interfaces.config_resolver import ConfigResolver
from app.modules.ingestion.domain.models import (
    IngestionPipelineContext,
    IngestionRequest,
    IngestionSubmission,
)
from app.db.repositories.document_library_repository import DocumentLibraryRepository
from app.modules.ingestion.interfaces.persistence import DocumentStore, IngestionTaskStore


class IngestionTaskDispatcher(ABC):
    @abstractmethod
    async def dispatch(self, context: IngestionPipelineContext) -> None:
        """Send the ingestion workflow to an async worker."""


class IngestionApplicationService:
    def __init__(
        self,
        config_resolver: ConfigResolver,
        task_dispatcher: IngestionTaskDispatcher,
        document_store: DocumentStore,
        ingestion_task_store: IngestionTaskStore,
        document_library_repository: DocumentLibraryRepository,
        session: AsyncSession,
    ) -> None:
        self._config_resolver = config_resolver
        self._task_dispatcher = task_dispatcher
        self._document_store = document_store
        self._ingestion_task_store = ingestion_task_store
        self._document_library_repository = document_library_repository
        self._session = session

    async def submit(self, request: IngestionRequest) -> IngestionSubmission:
        if request.library_id:
            lib = await self._document_library_repository.get_for_tenant_kb(
                request.library_id,
                tenant_id=request.tenant_id,
                kb_id=request.kb_id,
            )
            if lib is None:
                raise ValueError("文档库不存在或与租户/知识库不匹配")
        pipeline = await self._config_resolver.resolve_pipeline(
            tenant_id=request.tenant_id,
            kb_id=request.kb_id,
        )
        document = await self._document_store.create(
            tenant_id=request.tenant_id,
            kb_id=request.kb_id,
            source_uri=request.source_uri,
            filename=request.filename,
            mime_type=request.mime_type,
            status="PENDING",
            library_id=request.library_id,
        )
        task = await self._ingestion_task_store.create(
            tenant_id=request.tenant_id,
            kb_id=request.kb_id,
            document_id=document.id,
            payload={
                "source_uri": request.source_uri,
                "filename": request.filename,
                "mime_type": request.mime_type,
                "metadata": request.metadata,
            },
            status="PENDING",
        )

        context = IngestionPipelineContext(
            task_id=task.id,
            document_id=document.id,
            tenant_id=request.tenant_id,
            kb_id=request.kb_id,
            pipeline=pipeline,
        )
        # 解析在独立 Session 中执行，须先提交当前事务，否则新连接读不到未提交的 ingestion_task / document
        await self._session.commit()
        await self._task_dispatcher.dispatch(context)
        return IngestionSubmission(
            task_id=task.id,
            document_id=document.id,
        )
