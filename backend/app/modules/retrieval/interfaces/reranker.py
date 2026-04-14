from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.libs.doc_models import RetrievalCandidate


class RerankerAdapter(ABC):
    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: list[RetrievalCandidate],
        config: dict[str, Any],
    ) -> list[RetrievalCandidate]:
        """Reorder recall candidates and optionally enrich scores."""

