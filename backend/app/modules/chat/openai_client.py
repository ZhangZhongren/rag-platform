from __future__ import annotations

from openai import AsyncOpenAI

from app.core.config import get_settings
from app.modules.chat.llm_config import LlmRuntimeConfig


def _normalize_openai_base_url(base: str, *, provider: str) -> str:
    """OpenAI SDK 会请求 {base_url}/chat/completions，故 base 须以 /v1 结尾。Ollama 兼容口在 /v1/*。"""
    b = base.strip().rstrip("/")
    if provider == "ollama" and b and not b.endswith("/v1"):
        b = f"{b}/v1"
    return b


def build_async_openai_client(cfg: LlmRuntimeConfig) -> tuple[AsyncOpenAI | None, str | None]:
    """根据对话配置构造 OpenAI 兼容客户端。失败时返回 (None, 错误说明)。"""
    settings = get_settings()
    raw = (cfg.base_url or settings.openai.base_url or "").strip() or ""
    base = _normalize_openai_base_url(raw, provider=cfg.provider) if raw else None
    key = (cfg.api_key or settings.openai.api_key or "").strip() or None
    if cfg.provider == "ollama" and not key:
        key = "ollama"
    if not key:
        return None, "未配置 API Key：请在对话设置中填写，或设置环境变量 OPENAI_API_KEY。"
    kwargs: dict[str, str] = {"api_key": key}
    if base:
        kwargs["base_url"] = base.rstrip("/")
    return AsyncOpenAI(**kwargs), None
