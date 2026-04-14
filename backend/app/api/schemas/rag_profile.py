from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.chat.system_prompt_defaults import DEFAULT_PROMPT_RAG


class ModelPresetOut(BaseModel):
    id: str
    name: str
    sort_order: int
    provider: Literal["openai_compatible", "ollama"]
    base_url: str | None = None
    model: str
    max_tokens: int
    temperature: float
    top_p: float | None = None
    api_key_set: bool = False
    created_at: datetime
    updated_at: datetime


class ModelPresetCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    provider: Literal["openai_compatible", "ollama"] = "openai_compatible"
    base_url: str | None = None
    api_key: str | None = None
    model: str = Field(..., min_length=1, max_length=128)
    max_tokens: int = Field(default=4096, ge=64, le=200000)
    temperature: float = Field(default=0.3, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)


class ModelPresetPatch(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    provider: Literal["openai_compatible", "ollama"] | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = Field(default=None, min_length=1)
    max_tokens: int | None = Field(default=None, ge=64, le=200000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)


class ModelPresetReorderBody(BaseModel):
    ordered_ids: list[str] = Field(..., min_length=1)


class SystemPromptOut(BaseModel):
    id: str
    name: str
    sort_order: int
    prompt_rag: str
    prompt_no_kb: str | None
    created_at: datetime
    updated_at: datetime


class SystemPromptCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    prompt_rag: str = Field(default=DEFAULT_PROMPT_RAG, min_length=1)
    prompt_no_kb: str | None = Field(default=None, description="为空则使用内置默认（无检索片段时的系统提示）")


class SystemPromptPatch(BaseModel):
    name: str | None = Field(default=None, max_length=128)
    prompt_rag: str | None = Field(default=None, min_length=1)
    prompt_no_kb: str | None = None


class SystemPromptReorderBody(BaseModel):
    ordered_ids: list[str] = Field(..., min_length=1)


class RagProfileOut(BaseModel):
    model_presets: list[ModelPresetOut]
    system_prompts: list[SystemPromptOut]
    default_kb_ids: list[str]
    default_model_preset_id: str | None
    default_system_prompt_id: str | None


class RagProfilePatch(BaseModel):
    default_kb_ids: list[str] | None = None
    default_model_preset_id: str | None = None
    default_system_prompt_id: str | None = None
