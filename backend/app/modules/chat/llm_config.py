from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


def merge_llm_model_name_sources(json_model: str | None, other_model: str | None) -> str | None:
    """合并原始 JSON / 列上的 model 与解析后的名称；Ollama 常为 name:tag，优先保留含冒号且更完整的一方。"""
    j = (json_model or "").strip()
    c = (other_model or "").strip()
    if not j and not c:
        return None
    if not j:
        return c or None
    if not c:
        return j
    if j == c:
        return j
    if ":" in j and ":" not in c:
        return j
    if ":" in c and ":" not in j:
        return c
    return j if len(j) >= len(c) else c


class LlmRuntimeConfig(BaseModel):
    """对话级 LLM 配置（OpenAI 兼容 API，含 Ollama 的 /v1 兼容模式）。"""

    provider: Literal["openai_compatible", "ollama"] = Field(
        default="openai_compatible",
        description="ollama 使用 OpenAI 兼容端点（如 http://host:11434/v1）",
    )
    base_url: str | None = Field(default=None, description="为空则使用服务端 OPENAI_BASE_URL")
    api_key: str | None = Field(default=None, description="为空则使用服务端 OPENAI_API_KEY；Ollama 可填任意非空占位")
    model: str = Field(default="gpt-4o-mini", min_length=1)
    max_tokens: int = Field(default=4096, ge=64, le=200000)
    temperature: float = Field(default=0.3, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)


class LlmRuntimePatch(BaseModel):
    """PATCH 时部分更新；未出现的字段保持原值。api_key 传 null 或空字符串表示清除已保存的密钥。"""

    provider: Literal["openai_compatible", "ollama"] | None = None
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    max_tokens: int | None = Field(default=None, ge=64, le=200000)
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
