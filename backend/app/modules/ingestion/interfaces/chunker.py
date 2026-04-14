from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.libs.doc_models import ChunkDocument, ParsedDocument


class ChunkerAdapter(ABC):
    @abstractmethod
    async def chunk(
        self,
        parsed_document: ParsedDocument,
        config: dict[str, Any],
    ) -> list[ChunkDocument]:
        """Split a normalized document into retrieval-ready chunks."""

