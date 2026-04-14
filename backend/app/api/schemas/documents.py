from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    kb_id: str
    library_id: str | None = None
    filename: str
    mime_type: str
    status: str
    source_uri: str
    created_at: datetime
    updated_at: datetime
    vector_synced_at: datetime | None


class DocumentDetailOut(DocumentSummaryOut):
    draft_content: dict[str, Any] | None = None


class DocumentDraftPatch(BaseModel):
    draft_content: dict[str, Any] = Field(..., description="含 metadata 与 blocks，与解析结果结构一致")


class VectorSyncResponse(BaseModel):
    document_id: str
    chunk_count: int
    embedding_dimension: int
    duration_ms: float
