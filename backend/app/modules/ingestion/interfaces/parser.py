from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from app.libs.doc_models import ParsedDocument


class DocumentParserAdapter(ABC):
    @abstractmethod
    async def parse(self, source_uri: str, config: dict[str, Any]) -> ParsedDocument:
        """Parse a source file into the platform's normalized document model."""

    @abstractmethod
    async def parse_with_context(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        document_id: str,
        source_uri: str,
        config: dict[str, Any],
    ) -> ParsedDocument:
        """Parse a source file with tenant/document context attached."""
