from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class QueryRewriterAdapter(ABC):
    @abstractmethod
    async def rewrite_queries(self, query_text: str, config: dict[str, Any]) -> list[str]:
        """返回用于向量检索的一条或多条子查询（多角度召回时多条）。"""

    async def rewrite(self, query_text: str, config: dict[str, Any]) -> str:
        """兼容旧调用：等价于取首条子查询。"""
        qs = await self.rewrite_queries(query_text, config)
        return qs[0] if qs else query_text

