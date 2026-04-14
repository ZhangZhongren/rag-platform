"""检索增强：使用应用级 OpenAI 兼容配置调用默认补全模型。"""

from __future__ import annotations

from app.core.config import get_settings
from app.modules.chat.llm_config import LlmRuntimeConfig
from app.modules.chat.openai_client import build_async_openai_client


async def chat_completion_text(
    *,
    system: str,
    user: str,
    temperature: float = 0.2,
    max_tokens: int = 1024,
) -> str:
    """返回模型纯文本输出（失败时抛错由调用方捕获）。"""
    settings = get_settings()
    cfg = LlmRuntimeConfig(
        provider="openai_compatible",
        model=settings.openai.default_chat_model,
        base_url=settings.openai.base_url,
        api_key=settings.openai.api_key,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    client, err = build_async_openai_client(cfg)
    if client is None:
        raise RuntimeError(err or "无法初始化 LLM 客户端：请配置 OPENAI_API_KEY 与 OPENAI_BASE_URL（Ollama 兼容填 /v1）。")
    r = await client.chat.completions.create(
        model=cfg.model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    msg = r.choices[0].message.content if r.choices else None
    return (msg or "").strip()
