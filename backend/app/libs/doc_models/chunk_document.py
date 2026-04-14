from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChunkMetadata(BaseModel):
    source_uri: str
    filename: str
    page_number: int | None = None
    heading_path: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)


class ChunkDocument(BaseModel):
    tenant_id: str
    kb_id: str
    document_id: str
    chunk_id: str
    ordinal: int
    text: str
    metadata: ChunkMetadata

