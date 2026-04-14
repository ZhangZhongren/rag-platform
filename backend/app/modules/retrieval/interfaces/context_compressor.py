from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.libs.doc_models import RetrievalCandidate


class ContextCompressorAdapter(ABC):
    @abstractmethod
    async def compress(
        self,
        query: str,
        candidates: list[RetrievalCandidate],
        config: dict[str, Any],
    ) -> list[RetrievalCandidate]:
        """重排后对片段去冗余、压缩表述；不改变 chunk_id / document_id。"""
