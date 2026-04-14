from __future__ import annotations

from time import perf_counter

from app.core.error_taxonomy import classify_exception, format_task_error_message
from app.core.logging import get_logger
from app.db.repositories.config_repository import ConfigInstanceRepository
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.ingestion_task_repository import IngestionTaskRepository
from app.modules.config_center.infrastructure.default_config_resolver import DefaultConfigResolver
from app.modules.ingestion.domain.task_status import IngestionTaskStatus
from app.modules.ingestion.infrastructure.provider_registry import ProviderRegistry
from app.modules.ingestion.interfaces.parser import DocumentParserAdapter


logger = get_logger(__name__)


class IngestionPipelineExecutor:
    """仅解析文档并写入 document.draft_content；向量化由 DocumentIndexService 触发。"""

    def __init__(
        self,
        *,
        config_repository: ConfigInstanceRepository,
        document_repository: DocumentRepository,
        task_repository: IngestionTaskRepository,
        parser_registry: ProviderRegistry[DocumentParserAdapter],
    ) -> None:
        self._config_resolver = DefaultConfigResolver(config_repository)
        self._document_repository = document_repository
        self._task_repository = task_repository
        self._parser_registry = parser_registry

    async def execute(self, task_id: str) -> dict[str, object]:
        task = await self._task_repository.get(task_id)
        if task is None:
            raise ValueError(f"Ingestion task '{task_id}' was not found")

        timings_ms: dict[str, float] = {}
        t_pipeline = perf_counter()

        await self._task_repository.mark_status(task_id, status=IngestionTaskStatus.RUNNING_RESOLVE)
        await self._document_repository.update_status(task.document_id, "RUNNING")

        try:
            t0 = perf_counter()
            pipeline = await self._config_resolver.resolve_pipeline(task.tenant_id, task.kb_id)
            timings_ms["resolve_config_ms"] = round((perf_counter() - t0) * 1000, 2)
            logger.info(
                "ingestion phase=resolve_config task_id=%s document_id=%s duration_ms=%s",
                task_id,
                task.document_id,
                timings_ms["resolve_config_ms"],
            )

            await self._task_repository.mark_status(
                task_id,
                status=IngestionTaskStatus.RUNNING_PARSE,
                merge_payload={"timings_ms": dict(timings_ms), "phase": IngestionTaskStatus.RUNNING_PARSE},
            )

            parser = self._parser_registry.get(pipeline.parser.provider)

            t1 = perf_counter()
            parsed = await parser.parse_with_context(
                tenant_id=task.tenant_id,
                kb_id=task.kb_id,
                document_id=task.document_id,
                source_uri=task.payload["source_uri"],
                config=pipeline.parser.parameters,
            )
            timings_ms["parse_ms"] = round((perf_counter() - t1) * 1000, 2)
            logger.info(
                "ingestion phase=parse task_id=%s document_id=%s duration_ms=%s block_count=%s",
                task_id,
                task.document_id,
                timings_ms["parse_ms"],
                len(parsed.blocks),
            )

            draft_content = {
                "metadata": parsed.metadata.model_dump(),
                "blocks": [b.model_dump() for b in parsed.blocks],
            }
            await self._document_repository.save_draft(
                task.document_id,
                draft_content=draft_content,
                status="PARSED",
                clear_vector_sync=True,
            )

            timings_ms["total_ms"] = round((perf_counter() - t_pipeline) * 1000, 2)

            await self._task_repository.mark_status(
                task_id,
                status=IngestionTaskStatus.SUCCESS,
                merge_payload={"timings_ms": dict(timings_ms), "phase": "PARSED", "note": "await_vector_sync"},
            )
            logger.info(
                "ingestion parse completed task_id=%s document_id=%s — 请在文档库中编辑并手动同步向量",
                task_id,
                task.document_id,
            )
            return {
                "task_id": task_id,
                "document_id": task.document_id,
                "status": IngestionTaskStatus.SUCCESS,
                "block_count": len(parsed.blocks),
                "timings_ms": timings_ms,
                "next_step": "edit_draft_and_sync_vector",
            }
        except Exception as exc:
            err = format_task_error_message(exc)
            kind = classify_exception(exc)
            await self._task_repository.mark_status(
                task_id,
                status=IngestionTaskStatus.FAILED,
                error_message=err,
                merge_payload={"failed_kind": kind, "timings_ms": timings_ms},
            )
            await self._document_repository.update_status(task.document_id, "FAILED")
            logger.exception(
                "ingestion failed task_id=%s document_id=%s error_kind=%s",
                task_id,
                task.document_id,
                kind,
            )
            raise
