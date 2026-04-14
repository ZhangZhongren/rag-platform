"""重排后使用默认 LLM 对片段去冗余、提炼关键句（仍绑定原 chunk_id）。"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.logging import get_logger
from app.libs.doc_models import RetrievalCandidate
from app.modules.retrieval.infrastructure.llm_completion import chat_completion_text
from app.modules.retrieval.interfaces.context_compressor import ContextCompressorAdapter

logger = get_logger(__name__)


def _parse_excerpts(raw: str) -> dict[str, str]:
    s = (raw or "").strip()
    if not s:
        return {}
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.I)
    if fence:
        s = fence.group(1).strip()
    if not s.startswith("{"):
        m = re.search(r"\{[\s\S]*\}", s)
        if m:
            s = m.group(0)
    try:
        data = json.loads(s)
    except json.JSONDecodeError:
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in data.items():
        if isinstance(k, str) and isinstance(v, str) and v.strip():
            out[k] = v.strip()
    return out


class LlmContextCompressorAdapter(ContextCompressorAdapter):
    async def compress(
        self,
        query: str,
        candidates: list[RetrievalCandidate],
        config: dict[str, Any],
    ) -> list[RetrievalCandidate]:
        if not candidates:
            return []
        max_items = int(config.get("compress_max_chunks") or 8)
        max_items = max(1, min(24, max_items))
        cands = candidates[:max_items]

        lines = []
        for i, c in enumerate(cands):
            lines.append(f"[{i}] chunk_id={c.chunk_id}\n{c.text[:4000]}")
        system = (
            "你是上下文压缩助手。输入为检索到的若干片段，请去冗余、各保留最相关的少量关键句（可轻度合并句子），"
            "不要编造事实。输出 JSON 对象：键为 chunk_id（必须与输入完全一致），值为压缩后的摘录字符串。"
        )
        user = f"用户问题：{query}\n\n---\n" + "\n\n---\n".join(lines)
        try:
            raw = await chat_completion_text(system=system, user=user, temperature=0.1, max_tokens=2048)
        except Exception as e:
            logger.warning("llm context compress failed: %s", e)
            return candidates

        excerpts = _parse_excerpts(raw)
        if not excerpts:
            return candidates

        out: list[RetrievalCandidate] = []
        for c in candidates:
            ex = excerpts.get(c.chunk_id)
            if ex:
                meta = {**c.metadata, "context_compressed": True}
                out.append(c.model_copy(update={"text": ex, "metadata": meta}))
            else:
                out.append(c)
        return out
