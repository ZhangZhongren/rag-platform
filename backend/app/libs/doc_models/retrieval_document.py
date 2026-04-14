from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class RetrievalCandidate(BaseModel):
    chunk_id: str
    document_id: str
    text: str
    score: float
    rerank_score: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    query: str
    rewritten_query: str | None = None
    """LLM 多路改写时的子查询列表（单条时可为 None）。"""
    rewritten_queries: list[str] | None = None
    candidates: list[RetrievalCandidate] = Field(default_factory=list)

