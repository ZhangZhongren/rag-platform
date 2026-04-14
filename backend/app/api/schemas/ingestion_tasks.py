from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class IngestionTaskStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    kb_id: str
    document_id: str
    status: str
    payload: dict[str, Any]
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class ExcelImportItem(BaseModel):
    """Excel 行对应的一条入库任务。"""

    row: int
    task_id: str
    document_id: str


class ExcelImportResponse(BaseModel):
    items: list[ExcelImportItem]
    skipped_empty_rows: int
