from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.db.models.chat_message import ChatMessage


def build_chat_history_for_llm(
    prior_messages: list[ChatMessage],
    *,
    max_turns: int = 10,
    max_total_chars: int = 12000,
    max_message_chars: int = 8000,
) -> list[dict[str, str]]:
    """将当前用户消息之前的对话转为 OpenAI 风格 messages（仅 user/assistant，按时间序）。

    用于在「系统提示 + 本轮检索内容」之前插入多轮上下文；过长时从最早一轮开始丢弃，
    并在总字符仍超限时继续丢最旧消息。
    """
    out: list[dict[str, str]] = []
    for m in prior_messages:
        if m.role not in ("user", "assistant"):
            continue
        text = (m.content or "").strip()
        if not text:
            continue
        if len(text) > max_message_chars:
            text = text[:max_message_chars] + "…"
        out.append({"role": m.role, "content": text})

    max_items = max(0, max_turns) * 2
    if len(out) > max_items:
        out = out[-max_items:]

    while out and sum(len(x["content"]) for x in out) > max_total_chars:
        out.pop(0)

    return out
