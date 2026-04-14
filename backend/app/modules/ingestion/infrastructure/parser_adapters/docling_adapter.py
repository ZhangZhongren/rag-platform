from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from app.core.exceptions import AdapterExecutionError, ConfigurationError
from app.libs.doc_models import ParsedDocument, ParsedMetadata
from app.modules.ingestion.infrastructure.parser_adapters.plaintext_parser import (
    PlaintextParserAdapter,
)
from app.modules.ingestion.interfaces.parser import DocumentParserAdapter


class DoclingParserAdapter(DocumentParserAdapter):
    def __init__(self) -> None:
        self._fallback = PlaintextParserAdapter()
        self._docling_extensions = {".pdf", ".docx", ".doc", ".html", ".htm", ".md"}

    async def parse(self, source_uri: str, config: dict[str, object]) -> ParsedDocument:
        raise NotImplementedError("Use parse_with_context for docling parser")

    async def parse_with_context(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        document_id: str,
        source_uri: str,
        config: dict[str, object],
    ) -> ParsedDocument:
        path = self._resolve_local_path(source_uri)
        suffix = path.suffix.lower()
        if suffix == ".txt":
            return await self._fallback.parse_with_context(
                tenant_id=tenant_id,
                kb_id=kb_id,
                document_id=document_id,
                source_uri=source_uri,
                config=config,
            )

        if suffix not in self._docling_extensions:
            raise AdapterExecutionError(
                f"Unsupported file type for docling parser: '{suffix}'. "
                "Supported formats: pdf, docx, doc, html, md, txt."
            )

        markdown_text = await asyncio.to_thread(self._convert_to_text, path, config)
        blocks = self._fallback.split_blocks(markdown_text)
        return ParsedDocument(
            tenant_id=tenant_id,
            kb_id=kb_id,
            document_id=document_id,
            metadata=ParsedMetadata(
                source_uri=source_uri,
                filename=path.name,
                mime_type=self._fallback.detect_mime_type(suffix),
                attributes={
                    "parser_provider": "docling",
                    "export_format": "text",
                },
            ),
            blocks=blocks,
        )

    def _convert_to_text(self, path: Path, config: dict[str, object]) -> str:
        converter = self._get_converter()
        max_num_pages = int(config.get("max_num_pages", 2**31 - 1))
        max_file_size = int(config.get("max_file_size", 2**63 - 1))
        try:
            result = converter.convert(
                path,
                raises_on_error=True,
                max_num_pages=max_num_pages,
                max_file_size=max_file_size,
            )
        except Exception as exc:
            raise AdapterExecutionError(
                f"Docling failed to parse '{path.name}': {exc}"
            ) from exc

        if not hasattr(result, "document") or result.document is None:
            raise AdapterExecutionError(f"Docling returned no document for '{path.name}'")

        text = result.document.export_to_text()
        if not text.strip():
            # Fallback for documents that export better as markdown.
            text = result.document.export_to_markdown()
        if not text.strip():
            raise AdapterExecutionError(f"Docling produced empty content for '{path.name}'")
        return text

    @staticmethod
    @lru_cache(maxsize=1)
    def _get_converter():
        try:
            from docling.document_converter import DocumentConverter
        except ImportError as exc:
            raise ConfigurationError(
                "Docling is not installed. Install backend dependencies or run "
                "`pip install docling` in the backend environment."
            ) from exc

        return DocumentConverter()

    def _resolve_local_path(self, source_uri: str) -> Path:
        if source_uri.startswith("file://"):
            parsed = urlparse(source_uri)
            return Path(parsed.path)
        return Path(source_uri)
