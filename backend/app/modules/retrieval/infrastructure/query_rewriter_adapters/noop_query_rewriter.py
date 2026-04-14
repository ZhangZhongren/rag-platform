from __future__ import annotations

from app.modules.retrieval.interfaces.query_rewriter import QueryRewriterAdapter


class NoopQueryRewriterAdapter(QueryRewriterAdapter):
    async def rewrite_queries(self, query_text: str, config: dict[str, object]) -> list[str]:
        s = (query_text or "").strip()
        return [s if s else query_text]

