from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.libs.doc_models import EmbeddingBatch


class EmbeddingAdapter(ABC):
    @abstractmethod
    async def embed(
        self,
        texts: list[str],
        config: dict[str, Any],
        task_type: str = "passage",
    ) -> EmbeddingBatch:
        """Convert a batch of texts into embedding vectors."""
