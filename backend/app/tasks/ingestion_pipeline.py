from __future__ import annotations

import asyncio

from app.db.repositories.config_repository import ConfigInstanceRepository
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.ingestion_task_repository import IngestionTaskRepository
from app.db.session import SessionLocal, prepare_session
from app.modules.ingestion.application.executor import IngestionPipelineExecutor
from app.modules.ingestion.infrastructure.parser_adapters.docling_adapter import DoclingParserAdapter
from app.modules.ingestion.infrastructure.parser_adapters.plaintext_parser import PlaintextParserAdapter
from app.modules.ingestion.infrastructure.provider_registry import ProviderRegistry
from app.modules.ingestion.interfaces.parser import DocumentParserAdapter
from app.tasks.celery_app import celery_app


@celery_app.task(name="ingestion.execute")
def execute_ingestion(task_id: str) -> dict[str, object]:
    return asyncio.run(_execute_ingestion_async(task_id))


async def _execute_ingestion_async(task_id: str) -> dict[str, object]:
    async with SessionLocal() as session:
        await prepare_session(session)
        parser_registry = ProviderRegistry[DocumentParserAdapter](
            {
                "docling": DoclingParserAdapter(),
                "plaintext": PlaintextParserAdapter(),
            }
        )
        executor = IngestionPipelineExecutor(
            config_repository=ConfigInstanceRepository(session),
            document_repository=DocumentRepository(session),
            task_repository=IngestionTaskRepository(session),
            parser_registry=parser_registry,
        )
        try:
            result = await executor.execute(task_id)
            await session.commit()
            return result
        except Exception:
            await session.rollback()
            raise
