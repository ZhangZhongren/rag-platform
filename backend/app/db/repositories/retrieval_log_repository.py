from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.retrieval_log import RetrievalLog
from app.db.repositories.base import SQLAlchemyRepository


class RetrievalLogRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        query_text: str,
        top_k: int,
        result_payload: dict,
        latency_ms: int | None = None,
    ) -> RetrievalLog:
        entity = RetrievalLog(
            tenant_id=tenant_id,
            kb_id=kb_id,
            query_text=query_text,
            top_k=top_k,
            latency_ms=latency_ms,
            result_payload=result_payload,
        )
        self.session.add(entity)
        await self.session.flush()
        return entity

