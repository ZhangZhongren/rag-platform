"""Ollama 原生 HTTP API（/api/chat），不经过 OpenAI 兼容层与 openai SDK。"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.modules.chat.llm_config import LlmRuntimeConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class OllamaNativeHandle:
    """标记使用原生 Ollama；base_url 为服务根，如 http://127.0.0.1:11434（无 /v1）。"""

    base_url: str


def resolve_ollama_root_url(cfg: LlmRuntimeConfig) -> str | None:
    """从预设或环境变量得到 Ollama 根地址，去掉 /v1 后缀。"""
    settings = get_settings()
    raw = (cfg.base_url or settings.openai.base_url or "").strip()
    if not raw:
        return None
    b = raw.rstrip("/")
    if b.endswith("/v1"):
        b = b[:-3].rstrip("/")
    return b or None


def _chat_url(base: str) -> str:
    return base.rstrip("/") + "/api/chat"


def _options(
    *,
    temperature: float,
    num_predict: int,
    top_p: float | None,
) -> dict[str, Any]:
    opt: dict[str, Any] = {"temperature": temperature, "num_predict": num_predict}
    if top_p is not None:
        opt["top_p"] = top_p
    return opt


async def ollama_chat_once(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.3,
    num_predict: int = 4096,
    top_p: float | None = None,
) -> str:
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": _options(temperature=temperature, num_predict=num_predict, top_p=top_p),
    }
    timeout = httpx.Timeout(300.0, connect=30.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        r = await client.post(_chat_url(base_url), json=body)
        try:
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            logger.warning("ollama /api/chat error: %s %s", e.response.status_code, e.response.text[:500])
            raise
        data = r.json()
    msg = data.get("message") if isinstance(data, dict) else None
    if isinstance(msg, dict):
        return (msg.get("content") or "").strip()
    return ""


async def ollama_chat_stream(
    base_url: str,
    model: str,
    messages: list[dict[str, str]],
    *,
    temperature: float,
    num_predict: int,
    top_p: float | None,
) -> AsyncIterator[str]:
    body: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "stream": True,
        "options": _options(temperature=temperature, num_predict=num_predict, top_p=top_p),
    }
    timeout = httpx.Timeout(300.0, connect=30.0)
    prefix = ""
    async with httpx.AsyncClient(timeout=timeout) as client:
        async with client.stream("POST", _chat_url(base_url), json=body) as response:
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError:
                err_body = await response.aread()
                logger.warning("ollama stream error: %s", err_body[:800].decode(errors="replace"))
                raise
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(data, dict):
                    continue
                if data.get("error"):
                    raise RuntimeError(str(data["error"]))
                msg = data.get("message")
                if not isinstance(msg, dict):
                    if data.get("done"):
                        break
                    continue
                content = msg.get("content") or ""
                if not content and data.get("done"):
                    break
                if not content:
                    continue
                # 兼容 Ollama 每帧返回「当前全文」或「纯增量」
                if prefix and content.startswith(prefix):
                    delta = content[len(prefix) :]
                    prefix = content
                else:
                    delta = content
                    prefix += content
                if delta:
                    yield delta
                if data.get("done"):
                    break
