from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.modules.config_center.domain.models import PipelineConfig


class IngestionRequest(BaseModel):
    tenant_id: str
    kb_id: str
    source_uri: str
    filename: str
    mime_type: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    """归入的文档库（须属于同一租户且 kb_id 与请求一致）。"""
    library_id: str | None = None


class IngestionPipelineContext(BaseModel):
    task_id: str
    document_id: str
    tenant_id: str
    kb_id: str
    pipeline: PipelineConfig


class IngestionSubmission(BaseModel):
    task_id: str
    document_id: str
    status: str = "PENDING"

