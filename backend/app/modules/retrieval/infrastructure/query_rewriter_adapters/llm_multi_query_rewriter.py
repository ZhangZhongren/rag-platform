"""LLM 将长问句拆成多条短检索子句，用于多角度向量召回。"""

from __future__ import annotations

import json
import re
from typing import Any

from app.core.logging import get_logger
from app.modules.retrieval.infrastructure.llm_completion import chat_completion_text
from app.modules.retrieval.interfaces.query_rewriter import QueryRewriterAdapter

logger = get_logger(__name__)


def _parse_json_array(raw: str) -> list[str]:
    s = (raw or "").strip()
    if not s:
        return []
    # 尝试提取 ```json ... ``` 或首个 [...]
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", s, re.I)
    if fence:
        s = fence.group(1).strip()
    if not s.startswith("["):
        m = re.search(r"\[[\s\S]*\]", s)
        if m:
            s = m.group(0)
    try:
        data = json.loads(s)
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    out: list[str] = []
    for x in data:
        if isinstance(x, str) and x.strip():
            out.append(x.strip())
        elif isinstance(x, dict) and "q" in x and isinstance(x["q"], str) and x["q"].strip():
            out.append(x["q"].strip())
    return out


class LlmMultiQueryRewriterAdapter(QueryRewriterAdapter):
    async def rewrite_queries(self, query_text: str, config: dict[str, Any]) -> list[str]:
        q = (query_text or "").strip()
        if not q:
            return []
        max_q = int(config.get("llm_rewrite_max_queries") or 4)
        max_q = max(1, min(8, max_q))
        min_len = int(config.get("llm_rewrite_min_chars") or 80)
        if len(q) < min_len:
            return [q]

        system = (
            "你是检索查询改写助手。将用户问题拆成 1～N 条简短、可独立用于向量检索的子查询。"
            "长问题多角度覆盖；短问题可只输出 1 条与原句等价。"
            "只输出 JSON 数组，元素为字符串，不要其它文字。"
        )
        user = f"最多 {max_q} 条。\n用户问题：\n{q}"
        try:
            raw = await chat_completion_text(system=system, user=user, temperature=0.15, max_tokens=512)
        except Exception as e:
            logger.warning("llm multi-query rewrite failed: %s", e)
            return [q]
        parts = _parse_json_array(raw)
        if not parts:
            return [q]
        seen: set[str] = set()
        uniq: list[str] = []
        for p in parts[:max_q]:
            if p not in seen:
                seen.add(p)
                uniq.append(p)
        return uniq if uniq else [q]

    async def rewrite(self, query_text: str, config: dict[str, Any]) -> str:
        qs = await self.rewrite_queries(query_text, config)
        return qs[0] if qs else query_text
