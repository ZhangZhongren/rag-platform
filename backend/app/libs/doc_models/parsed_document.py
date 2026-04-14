from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ParsedMetadata(BaseModel):
    source_uri: str
    filename: str
    mime_type: str
    attributes: dict[str, Any] = Field(default_factory=dict)


class ParsedBlock(BaseModel):
    block_id: str
    text: str
    block_type: str = "text"
    page_number: int | None = None
    heading_path: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)


class ParsedDocument(BaseModel):
    tenant_id: str
    kb_id: str
    document_id: str
    metadata: ParsedMetadata
    blocks: list[ParsedBlock] = Field(default_factory=list)

