from __future__ import annotations

from app.core.config import get_settings
from app.modules.ingestion.application.services import IngestionTaskDispatcher
from app.modules.ingestion.domain.models import IngestionPipelineContext
from app.tasks.ingestion_pipeline import _execute_ingestion_async, execute_ingestion


class CeleryIngestionTaskDispatcher(IngestionTaskDispatcher):
    async def dispatch(self, context: IngestionPipelineContext) -> None:
        settings = get_settings()
        if settings.celery.task_always_eager:
            # 直接跑异步流水线，避免 Celery apply/delay 仍访问 Redis 结果后端，且保证请求返回前已写入 draft_content
            await _execute_ingestion_async(context.task_id)
            return
        execute_ingestion.delay(context.task_id)
