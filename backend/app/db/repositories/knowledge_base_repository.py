from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.knowledge_base import KnowledgeBase
from app.db.repositories.base import SQLAlchemyRepository


class KnowledgeBaseRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get(self, kb_id: str) -> KnowledgeBase | None:
        stmt: Select[tuple[KnowledgeBase]] = select(KnowledgeBase).where(KnowledgeBase.id == kb_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_by_tenant(self, tenant_id: str) -> list[KnowledgeBase]:
        stmt: Select[tuple[KnowledgeBase]] = (
            select(KnowledgeBase)
            .where(KnowledgeBase.tenant_id == tenant_id)
            .order_by(KnowledgeBase.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        tenant_id: str,
        name: str,
        description: str | None = None,
        status: str = "ACTIVE",
    ) -> KnowledgeBase:
        entity = KnowledgeBase(
            tenant_id=tenant_id,
            name=name,
            description=description,
            status=status,
        )
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def delete_by_id_for_tenant(self, kb_id: str, tenant_id: str) -> bool:
        row = await self.get(kb_id)
        if row is None or row.tenant_id != tenant_id:
            return False
        await self.session.delete(row)
        await self.session.flush()
        return True

