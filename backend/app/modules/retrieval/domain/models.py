from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.libs.doc_models import RetrievalResult
from app.modules.config_center.domain.models import PipelineConfig


class RetrievalRequest(BaseModel):
    tenant_id: str
    kb_id: str
    query: str
    top_k: int = 5
    filters: dict[str, Any] = Field(default_factory=dict)
    """每条向量命中向前后合并相邻 chunk 的数量（0 表示不合并）。缓解标题与正文被切块后，仅命中标题导致正文不出现。"""
    expand_neighbor_chunks: int = Field(default=2, ge=0, le=20)


class RetrievalPipelineContext(BaseModel):
    tenant_id: str
    kb_id: str
    request: RetrievalRequest
    pipeline: PipelineConfig


class RetrievalResponse(BaseModel):
    result: RetrievalResult

