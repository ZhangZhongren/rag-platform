from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.ingestion_task import IngestionTask
from app.db.repositories.base import SQLAlchemyRepository


class IngestionTaskRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        document_id: str,
        payload: dict,
        status: str = "PENDING",
    ) -> IngestionTask:
        entity = IngestionTask(
            tenant_id=tenant_id,
            kb_id=kb_id,
            document_id=document_id,
            payload=payload,
            status=status,
        )
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def get(self, task_id: str) -> IngestionTask | None:
        stmt: Select[tuple[IngestionTask]] = select(IngestionTask).where(IngestionTask.id == task_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def mark_status(
        self,
        task_id: str,
        *,
        status: str,
        error_message: str | None = None,
        merge_payload: dict[str, object] | None = None,
    ) -> IngestionTask | None:
        entity = await self.get(task_id)
        if entity is None:
            return None
        entity.status = status
        entity.error_message = error_message
        if merge_payload:
            pl = dict(entity.payload or {})
            progress = dict(pl.get("_progress") or {})
            progress.update(merge_payload)
            pl["_progress"] = progress
            entity.payload = pl
        await self.session.flush()
        return entity

