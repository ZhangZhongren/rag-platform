from __future__ import annotations

from abc import ABC, abstractmethod

from app.modules.config_center.domain.models import PipelineConfig


class ConfigResolver(ABC):
    @abstractmethod
    async def resolve_pipeline(self, tenant_id: str, kb_id: str) -> PipelineConfig:
        """Load the effective pipeline configuration for a knowledge base."""

