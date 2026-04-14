from __future__ import annotations

from app.libs.doc_models import RetrievalCandidate
from app.modules.retrieval.interfaces.reranker import RerankerAdapter


class NoopRerankerAdapter(RerankerAdapter):
    async def rerank(
        self,
        query: str,
        candidates: list[RetrievalCandidate],
        config: dict[str, object],
    ) -> list[RetrievalCandidate]:
        return candidates

