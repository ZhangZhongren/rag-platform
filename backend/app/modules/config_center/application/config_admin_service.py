from __future__ import annotations

from uuid import uuid4

from app.db.models.config_instance import ConfigInstance
from app.db.repositories.config_repository import ConfigInstanceRepository
from app.modules.config_center.domain.models import MODULE_NAMES, PipelineConfig
from app.modules.config_center.infrastructure.default_config_resolver import DefaultConfigResolver


class ConfigAdminService:
    """创建/更新配置实例，并在落库后校验合并后的 Pipeline 是否可被解析。"""

    def __init__(self, repository: ConfigInstanceRepository) -> None:
        self._repository = repository

    async def list_instances(
        self,
        *,
        tenant_id: str,
        kb_id: str | None = None,
        active_only: bool = False,
    ) -> list[ConfigInstance]:
        return await self._repository.list_for_management(
            tenant_id=tenant_id,
            kb_id=kb_id,
            active_only=active_only,
        )

    async def get_instance(self, config_id: str) -> ConfigInstance | None:
        return await self._repository.get_by_id(config_id)

    async def upsert_instance(
        self,
        *,
        tenant_id: str,
        kb_id: str | None,
        module: str,
        provider: str,
        version: str,
        payload: dict,
        is_active: bool = True,
        validate_effective: bool = True,
    ) -> ConfigInstance:
        if module not in MODULE_NAMES:
            raise ValueError(f"module 必须是 {list(MODULE_NAMES)} 之一，收到: {module!r}")
        entity = await self._repository.upsert(
            tenant_id=tenant_id,
            kb_id=kb_id,
            module=module,
            provider=provider,
            version=version,
            payload=payload,
            is_active=is_active,
        )
        if validate_effective:
            await self._assert_effective_pipeline_valid(tenant_id=tenant_id, row_kb_id=kb_id)
        return entity

    async def patch_instance(
        self,
        config_id: str,
        *,
        payload: dict | None = None,
        is_active: bool | None = None,
        validate_effective: bool = True,
    ) -> ConfigInstance | None:
        entity = await self._repository.get_by_id(config_id)
        if entity is None:
            return None
        updated = await self._repository.patch(
            config_id,
            payload=payload,
            is_active=is_active,
        )
        if validate_effective and updated is not None:
            await self._assert_effective_pipeline_valid(
                tenant_id=updated.tenant_id,
                row_kb_id=updated.kb_id,
            )
        return updated

    async def resolve_effective_pipeline(self, tenant_id: str, kb_id: str) -> PipelineConfig:
        resolver = DefaultConfigResolver(self._repository)
        return await resolver.resolve_pipeline(tenant_id=tenant_id, kb_id=kb_id)

    async def validate_pipeline_for_scope(self, tenant_id: str, kb_id: str) -> PipelineConfig:
        """对指定租户+知识库解析生效配置；若数据不完整或非法则抛异常。"""
        return await self.resolve_effective_pipeline(tenant_id, kb_id)

    async def _assert_effective_pipeline_valid(self, *, tenant_id: str, row_kb_id: str | None) -> None:
        """在写入某条配置后，用「租户默认」或「该 KB」视角校验合并结果。"""
        resolver = DefaultConfigResolver(self._repository)
        kb_for_resolve = row_kb_id if row_kb_id is not None else str(uuid4())
        await resolver.resolve_pipeline(tenant_id=tenant_id, kb_id=kb_for_resolve)
