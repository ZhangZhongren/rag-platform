from __future__ import annotations

import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

from app.libs.doc_models import ParsedBlock, ParsedDocument, ParsedMetadata
from app.modules.ingestion.interfaces.parser import DocumentParserAdapter


class _HTMLTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = data.strip()
        if value:
            self.parts.append(value)


class PlaintextParserAdapter(DocumentParserAdapter):
    async def parse(self, source_uri: str, config: dict[str, object]) -> ParsedDocument:
        raise NotImplementedError("Use parse_with_context for plaintext parser")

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
        raw_text = path.read_text(encoding="utf-8")
        text = self._normalize_text(raw_text, path.suffix.lower())
        blocks = self._split_blocks(text)
        return ParsedDocument(
            tenant_id=tenant_id,
            kb_id=kb_id,
            document_id=document_id,
            metadata=ParsedMetadata(
                source_uri=source_uri,
                filename=path.name,
                mime_type=self._detect_mime_type(path.suffix.lower()),
            ),
            blocks=blocks,
        )

    def _resolve_local_path(self, source_uri: str) -> Path:
        if source_uri.startswith("file://"):
            parsed = urlparse(source_uri)
            return Path(parsed.path)
        return Path(source_uri)

    def resolve_local_path(self, source_uri: str) -> Path:
        return self._resolve_local_path(source_uri)

    def _normalize_text(self, raw_text: str, suffix: str) -> str:
        if suffix in {".html", ".htm"}:
            parser = _HTMLTextExtractor()
            parser.feed(raw_text)
            return "\n\n".join(parser.parts)
        return raw_text

    def _split_blocks(self, text: str) -> list[ParsedBlock]:
        stripped = text.strip()
        if not stripped:
            return []
        segments = [segment.strip() for segment in re.split(r"\n\s*\n+", text) if segment.strip()]
        if not segments:
            segments = [stripped]
        return [
            ParsedBlock(
                block_id=f"block-{index + 1}",
                text=segment,
                block_type="text",
            )
            for index, segment in enumerate(segments)
        ]

    def split_blocks(self, text: str) -> list[ParsedBlock]:
        return self._split_blocks(text)

    def _detect_mime_type(self, suffix: str) -> str:
        if suffix in {".html", ".htm"}:
            return "text/html"
        if suffix in {".md", ".txt"}:
            return "text/plain"
        if suffix == ".pdf":
            return "application/pdf"
        if suffix == ".docx":
            return "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        if suffix == ".doc":
            return "application/msword"
        return "application/octet-stream"

    def detect_mime_type(self, suffix: str) -> str:
        return self._detect_mime_type(suffix)
