from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentLibraryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    kb_id: str
    name: str
    description: str | None
    created_at: datetime
    updated_at: datetime


class DocumentLibraryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    kb_id: str = Field(..., min_length=1)
    description: str | None = None
