from __future__ import annotations

from collections.abc import Mapping

from app.db.repositories.config_repository import ConfigInstanceRepository
from app.modules.config_center.domain.models import (
    MODULE_NAMES,
    ModuleConfig,
    PipelineConfig,
)
from app.modules.config_center.interfaces.config_resolver import ConfigResolver


class DefaultConfigResolver(ConfigResolver):
    def __init__(self, repository: ConfigInstanceRepository) -> None:
        self._repository = repository

    async def resolve_pipeline(self, tenant_id: str, kb_id: str) -> PipelineConfig:
        configs = await self._repository.list_active_for_scope(
            tenant_id=tenant_id,
            kb_id=kb_id,
        )
        effective = PipelineConfig.default().model_dump()

        # Prefer KB-level config over tenant defaults, and newer records over older ones.
        selected_modules: set[str] = set()
        for config in configs:
            if config.module in selected_modules:
                continue
            default_module = effective[config.module]
            payload = dict(config.payload or {})
            effective[config.module] = ModuleConfig(
                provider=config.provider,
                version=config.version,
                enabled=bool(payload.pop("enabled", default_module["enabled"])),
                parameters=self.merge(default_module["parameters"], payload),
            ).model_dump()
            selected_modules.add(config.module)

        for module in MODULE_NAMES:
            if module not in effective:
                raise ValueError(f"Missing effective config for module '{module}'")
        return PipelineConfig.model_validate(effective)

    @staticmethod
    def merge(base: Mapping[str, object], override: Mapping[str, object]) -> dict[str, object]:
        merged = dict(base)
        merged.update(override)
        return merged
