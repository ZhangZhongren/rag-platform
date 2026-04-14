from __future__ import annotations

from typing import Protocol

from app.modules.config_center.domain.models import ConfigSchemaDefinition, PipelineConfig
from app.modules.config_center.interfaces.config_resolver import ConfigResolver


class ConfigQueryService:
    def __init__(self, resolver: ConfigResolver) -> None:
        self._resolver = resolver

    async def get_pipeline_config(self, tenant_id: str, kb_id: str) -> PipelineConfig:
        return await self._resolver.resolve_pipeline(tenant_id=tenant_id, kb_id=kb_id)


class SchemaRegistry(Protocol):
    async def get_schema(self, module: str, provider: str, version: str) -> ConfigSchemaDefinition:
        """Return JSON schema metadata for a module/provider/version tuple."""
