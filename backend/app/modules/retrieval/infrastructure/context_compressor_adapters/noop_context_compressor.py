from __future__ import annotations

from typing import Any

from app.libs.doc_models import RetrievalCandidate
from app.modules.retrieval.interfaces.context_compressor import ContextCompressorAdapter


class NoopContextCompressorAdapter(ContextCompressorAdapter):
    async def compress(
        self,
        query: str,
        candidates: list[RetrievalCandidate],
        config: dict[str, Any],
    ) -> list[RetrievalCandidate]:
        return candidates
