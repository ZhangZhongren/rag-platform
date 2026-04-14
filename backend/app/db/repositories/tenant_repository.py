from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.tenant import Tenant
from app.db.repositories.base import SQLAlchemyRepository


class TenantRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get(self, tenant_id: str) -> Tenant | None:
        stmt: Select[tuple[Tenant]] = select(Tenant).where(Tenant.id == tenant_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_all(self) -> list[Tenant]:
        stmt: Select[tuple[Tenant]] = select(Tenant).order_by(Tenant.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(self, *, name: str, status: str = "ACTIVE") -> Tenant:
        entity = Tenant(name=name, status=status)
        self.session.add(entity)
        await self.session.flush()
        return entity
