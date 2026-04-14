from __future__ import annotations

from pydantic import BaseModel, Field


class EmbeddingBatch(BaseModel):
    provider: str
    model: str
    dimension: int
    vectors: list[list[float]] = Field(default_factory=list)

