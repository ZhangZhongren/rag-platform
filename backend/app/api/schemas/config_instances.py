from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ConfigInstanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    kb_id: str | None
    module: str
    provider: str
    version: str
    payload: dict[str, Any]
    is_active: bool
    created_at: datetime


class ConfigInstanceUpsertBody(BaseModel):
    tenant_id: str = Field(..., min_length=1)
    kb_id: str | None = None
    module: str = Field(..., min_length=1)
    provider: str = Field(..., min_length=1)
    version: str = "v1"
    payload: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True
    validate_effective: bool = True


class ConfigInstancePatchBody(BaseModel):
    payload: dict[str, Any] | None = None
    is_active: bool | None = None
    validate_effective: bool = True


class PipelineValidateBody(BaseModel):
    tenant_id: str
    kb_id: str


class PipelineValidateResponse(BaseModel):
    ok: bool = True
    pipeline: dict[str, Any]
