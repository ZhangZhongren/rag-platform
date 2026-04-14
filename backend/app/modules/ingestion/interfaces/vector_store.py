from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field

from app.libs.doc_models import ChunkDocument, RetrievalCandidate


class IndexHandle(BaseModel):
    index_name: str
    backend: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class UpsertResult(BaseModel):
    index_name: str
    row_count: int
    metadata: dict[str, Any] = Field(default_factory=dict)


class DeleteResult(BaseModel):
    deleted_count: int
    metadata: dict[str, Any] = Field(default_factory=dict)


class VectorStoreAdapter(ABC):
    @abstractmethod
    async def create_index(self, index_config: dict[str, Any]) -> IndexHandle:
        """Ensure that the physical vector index exists and is ready to use."""

    @abstractmethod
    async def upsert(
        self,
        chunks: list[ChunkDocument],
        vectors: list[list[float]],
        index_config: dict[str, Any],
    ) -> UpsertResult:
        """Persist chunks and vectors into the configured vector backend."""

    @abstractmethod
    async def search(
        self,
        query_vector: list[float],
        search_config: dict[str, Any],
    ) -> list[RetrievalCandidate]:
        """Run ANN/vector search and return normalized candidates."""

    @abstractmethod
    async def delete(
        self,
        filter_expression: dict[str, Any],
        index_config: dict[str, Any],
    ) -> DeleteResult:
        """Delete vectors by normalized filter expression."""

