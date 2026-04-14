from __future__ import annotations

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.config_instance import ConfigInstance
from app.db.repositories.base import SQLAlchemyRepository


class ConfigInstanceRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_active_for_scope(self, tenant_id: str, kb_id: str) -> list[ConfigInstance]:
        stmt: Select[tuple[ConfigInstance]] = (
            select(ConfigInstance)
            .where(
                ConfigInstance.tenant_id == tenant_id,
                ConfigInstance.is_active.is_(True),
                or_(ConfigInstance.kb_id == kb_id, ConfigInstance.kb_id.is_(None)),
            )
            .order_by(
                ConfigInstance.module.asc(),
                ConfigInstance.kb_id.is_(None).asc(),
                ConfigInstance.created_at.desc(),
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_for_management(
        self,
        *,
        tenant_id: str,
        kb_id: str | None = None,
        active_only: bool = False,
    ) -> list[ConfigInstance]:
        stmt: Select[tuple[ConfigInstance]] = select(ConfigInstance).where(ConfigInstance.tenant_id == tenant_id)
        if kb_id is not None:
            stmt = stmt.where(or_(ConfigInstance.kb_id.is_(None), ConfigInstance.kb_id == kb_id))
        if active_only:
            stmt = stmt.where(ConfigInstance.is_active.is_(True))
        stmt = stmt.order_by(
            ConfigInstance.module.asc(),
            ConfigInstance.kb_id.is_(None).asc(),
            ConfigInstance.created_at.desc(),
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_id(self, config_id: str) -> ConfigInstance | None:
        stmt = select(ConfigInstance).where(ConfigInstance.id == config_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def patch(
        self,
        config_id: str,
        *,
        payload: dict | None = None,
        is_active: bool | None = None,
    ) -> ConfigInstance | None:
        entity = await self.get_by_id(config_id)
        if entity is None:
            return None
        if payload is not None:
            entity.payload = payload
        if is_active is not None:
            entity.is_active = is_active
        await self.session.flush()
        return entity

    async def upsert(
        self,
        *,
        tenant_id: str,
        kb_id: str | None,
        module: str,
        provider: str,
        version: str,
        payload: dict,
        is_active: bool = True,
    ) -> ConfigInstance:
        stmt = select(ConfigInstance).where(
            ConfigInstance.tenant_id == tenant_id,
            ConfigInstance.kb_id == kb_id,
            ConfigInstance.module == module,
            ConfigInstance.provider == provider,
            ConfigInstance.version == version,
        )
        existing = (await self.session.execute(stmt)).scalar_one_or_none()
        if existing:
            existing.payload = payload
            existing.is_active = is_active
            await self.session.flush()
            return existing

        entity = ConfigInstance(
            tenant_id=tenant_id,
            kb_id=kb_id,
            module=module,
            provider=provider,
            version=version,
            payload=payload,
            is_active=is_active,
        )
        self.session.add(entity)
        await self.session.flush()
        return entity
