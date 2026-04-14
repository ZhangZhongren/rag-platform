from __future__ import annotations

import re
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.modules.chat.llm_config import LlmRuntimeConfig, merge_llm_model_name_sources
from app.modules.chat.ollama_native import (
    OllamaNativeHandle,
    ollama_chat_once,
    ollama_chat_stream,
    resolve_ollama_root_url,
)
from app.modules.chat.openai_client import build_async_openai_client
from app.modules.chat.system_prompt_defaults import DEFAULT_PROMPT_NO_KB, DEFAULT_PROMPT_RAG
from app.modules.retrieval.application.services import RetrievalApplicationService
from app.modules.retrieval.domain.models import RetrievalRequest


class KbQueueItem(TypedDict):
    tenant_id: str
    kb_id: str
    kb_name: str


class ChatGraphState(TypedDict, total=False):
    kb_items: list[KbQueueItem]
    query: str
    llm: dict[str, Any]
    """知识库完全未命中片段时，是否仍调用大模型做通用回答。"""
    allow_llm_without_kb: bool
    system_prompt_rag: str
    system_prompt_no_kb: str
    """当前轮之前的多轮对话（OpenAI 风格 user/assistant），不含本轮用户消息。"""
    chat_history: list[dict[str, str]]
    answer: str
    sources: list[dict[str, Any]]


@dataclass(slots=True)
class ChatFixedPlan:
    """无需流式或固定文案，直接返回整段 answer。"""

    answer: str
    sources: list[dict[str, Any]]


@dataclass(slots=True)
class ChatStreamPlan:
    """需对流式拼接的最终回答；sources 在流结束后一并落库。"""

    client: Any
    cfg: LlmRuntimeConfig
    # 实际请求的 model 字符串（合并 llm 字典与 cfg，含 Ollama 的 name:tag）
    api_model: str
    query: str
    sources: list[dict[str, Any]]
    mode: Literal["rag", "general"]
    system_prompt_rag: str
    system_prompt_no_kb: str
    context: str | None = None
    weak_match: bool = False
    chat_history: list[dict[str, str]] = field(default_factory=list)


def _parse_judge_llm(text: str) -> bool | None:
    """返回 True=足够，False=不足，None=无法解析（走分数兜底）。"""
    raw = (text or "").strip()
    if not raw:
        return None
    u = raw.upper()
    if re.search(r"\bYES\b", u) or u.startswith("Y"):
        return True
    if re.search(r"\bNO\b", u) or u.startswith("N"):
        return False
    if "是" in raw[:4] and "否" not in raw[:4]:
        return True
    if "否" in raw[:4] or "不" in raw[:4]:
        return False
    return None


def _messages_with_history(
    system_prompt: str,
    chat_history: list[dict[str, str]] | None,
    final_user_content: str,
) -> list[dict[str, str]]:
    msgs: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if chat_history:
        msgs.extend(chat_history)
    msgs.append({"role": "user", "content": final_user_content})
    return msgs


def _score_ok(candidates: list[Any]) -> bool:
    if not candidates:
        return False
    best = max((getattr(c, "score", 0.0) or 0.0) for c in candidates[:5])
    return best >= 0.32


async def _judge_sufficient(
    client: Any,
    cfg: LlmRuntimeConfig,
    model_name: str,
    query: str,
    context: str,
) -> bool | None:
    prompt = (
        "你是判断助手。根据「用户问题」与「检索片段」，判断片段是否足以直接支持回答该问题"
        "（不要求覆盖所有细节，但不允许凭片段明显无法作答或严重跑题）。\n"
        "只输出一行：YES 或 NO，不要其它文字。"
    )
    user = f"用户问题：\n{query}\n\n检索片段：\n{context[:12000]}"
    try:
        if isinstance(client, OllamaNativeHandle):
            raw = await ollama_chat_once(
                client.base_url,
                model_name,
                [{"role": "system", "content": prompt}, {"role": "user", "content": user}],
                temperature=0.0,
                num_predict=32,
                top_p=None,
            )
            return _parse_judge_llm(raw)
        r = await client.chat.completions.create(
            model=model_name,
            messages=[{"role": "system", "content": prompt}, {"role": "user", "content": user}],
            temperature=0.0,
            max_tokens=12,
        )
        raw = (r.choices[0].message.content or "").strip()
        return _parse_judge_llm(raw)
    except Exception:
        return None


async def _generate_answer(
    client: Any,
    cfg: LlmRuntimeConfig,
    api_model: str,
    query: str,
    context: str,
    weak_match: bool,
    system_prompt_rag: str,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    sys_prompt = system_prompt_rag
    if weak_match:
        sys_prompt += " 注意：以下片段经自动判断可能无法完整覆盖用户问题，请严格基于片段作答并说明不确定之处。"
    user_content = f"用户问题：{query}\n\n检索到的片段：\n{context}"
    kwargs: dict[str, Any] = {
        "messages": _messages_with_history(sys_prompt, chat_history, user_content),
        "temperature": cfg.temperature,
        "max_tokens": min(cfg.max_tokens, 8192),
    }
    if cfg.top_p is not None:
        kwargs["top_p"] = cfg.top_p
    if isinstance(client, OllamaNativeHandle):
        return await ollama_chat_once(
            client.base_url,
            api_model,
            kwargs["messages"],
            temperature=kwargs["temperature"],
            num_predict=kwargs["max_tokens"],
            top_p=kwargs.get("top_p"),
        )
    r = await client.chat.completions.create(
        model=api_model,
        messages=kwargs["messages"],
        temperature=kwargs["temperature"],
        max_tokens=kwargs["max_tokens"],
        top_p=kwargs.get("top_p"),
    )
    return (r.choices[0].message.content or "").strip()


async def _generate_without_kb_hits(
    client: Any,
    cfg: LlmRuntimeConfig,
    api_model: str,
    query: str,
    system_prompt_no_kb: str,
    chat_history: list[dict[str, str]] | None = None,
) -> str:
    """知识库无任何检索片段时，基于通用知识回答（需对话层显式开启）。"""
    sys_prompt = system_prompt_no_kb
    user_content = f"用户问题：\n{query.strip()}"
    kwargs: dict[str, Any] = {
        "messages": _messages_with_history(sys_prompt, chat_history, user_content),
        "temperature": cfg.temperature,
        "max_tokens": min(cfg.max_tokens, 8192),
    }
    if cfg.top_p is not None:
        kwargs["top_p"] = cfg.top_p
    if isinstance(client, OllamaNativeHandle):
        return await ollama_chat_once(
            client.base_url,
            api_model,
            kwargs["messages"],
            temperature=kwargs["temperature"],
            num_predict=kwargs["max_tokens"],
            top_p=kwargs.get("top_p"),
        )
    r = await client.chat.completions.create(
        model=api_model,
        messages=kwargs["messages"],
        temperature=kwargs["temperature"],
        max_tokens=kwargs["max_tokens"],
        top_p=kwargs.get("top_p"),
    )
    return (r.choices[0].message.content or "").strip()


async def _generate_answer_stream(
    client: Any,
    cfg: LlmRuntimeConfig,
    api_model: str,
    query: str,
    context: str,
    weak_match: bool,
    system_prompt_rag: str,
    chat_history: list[dict[str, str]] | None = None,
) -> AsyncIterator[str]:
    sys_prompt = system_prompt_rag
    if weak_match:
        sys_prompt += " 注意：以下片段经自动判断可能无法完整覆盖用户问题，请严格基于片段作答并说明不确定之处。"
    user_content = f"用户问题：{query}\n\n检索到的片段：\n{context}"
    kwargs: dict[str, Any] = {
        "messages": _messages_with_history(sys_prompt, chat_history, user_content),
        "temperature": cfg.temperature,
        "max_tokens": min(cfg.max_tokens, 8192),
        "stream": True,
    }
    if cfg.top_p is not None:
        kwargs["top_p"] = cfg.top_p
    if isinstance(client, OllamaNativeHandle):
        async for piece in ollama_chat_stream(
            client.base_url,
            api_model,
            kwargs["messages"],
            temperature=kwargs["temperature"],
            num_predict=kwargs["max_tokens"],
            top_p=kwargs.get("top_p"),
        ):
            yield piece
        return
    stream = await client.chat.completions.create(
        model=api_model,
        messages=kwargs["messages"],
        temperature=kwargs["temperature"],
        max_tokens=kwargs["max_tokens"],
        stream=True,
        top_p=kwargs.get("top_p"),
    )
    async for chunk in stream:
        ch = chunk.choices[0] if chunk.choices else None
        if ch is None:
            continue
        delta = getattr(ch, "delta", None)
        piece = getattr(delta, "content", None) if delta is not None else None
        if piece:
            yield piece


async def _generate_without_kb_hits_stream(
    client: Any,
    cfg: LlmRuntimeConfig,
    api_model: str,
    query: str,
    system_prompt_no_kb: str,
    chat_history: list[dict[str, str]] | None = None,
) -> AsyncIterator[str]:
    sys_prompt = system_prompt_no_kb
    user_content = f"用户问题：\n{query.strip()}"
    kwargs: dict[str, Any] = {
        "messages": _messages_with_history(sys_prompt, chat_history, user_content),
        "temperature": cfg.temperature,
        "max_tokens": min(cfg.max_tokens, 8192),
        "stream": True,
    }
    if cfg.top_p is not None:
        kwargs["top_p"] = cfg.top_p
    if isinstance(client, OllamaNativeHandle):
        async for piece in ollama_chat_stream(
            client.base_url,
            api_model,
            kwargs["messages"],
            temperature=kwargs["temperature"],
            num_predict=kwargs["max_tokens"],
            top_p=kwargs.get("top_p"),
        ):
            yield piece
        return
    stream = await client.chat.completions.create(
        model=api_model,
        messages=kwargs["messages"],
        temperature=kwargs["temperature"],
        max_tokens=kwargs["max_tokens"],
        stream=True,
        top_p=kwargs.get("top_p"),
    )
    async for chunk in stream:
        ch = chunk.choices[0] if chunk.choices else None
        if ch is None:
            continue
        delta = getattr(ch, "delta", None)
        piece = getattr(delta, "content", None) if delta is not None else None
        if piece:
            yield piece


async def iterate_chat_stream(plan: ChatStreamPlan) -> AsyncIterator[str]:
    h = plan.chat_history
    if plan.mode == "general":
        async for x in _generate_without_kb_hits_stream(
            plan.client,
            plan.cfg,
            plan.api_model,
            plan.query,
            plan.system_prompt_no_kb,
            h,
        ):
            yield x
    else:
        assert plan.context is not None
        async for x in _generate_answer_stream(
            plan.client,
            plan.cfg,
            plan.api_model,
            plan.query,
            plan.context,
            plan.weak_match,
            plan.system_prompt_rag,
            h,
        ):
            yield x


async def build_chat_plan(
    retrieval: RetrievalApplicationService,
    *,
    kb_items: list[KbQueueItem],
    query: str,
    llm: dict[str, Any],
    allow_llm_without_kb: bool,
    system_prompt_rag: str = DEFAULT_PROMPT_RAG,
    system_prompt_no_kb: str = DEFAULT_PROMPT_NO_KB,
    chat_history: list[dict[str, str]] | None = None,
) -> ChatFixedPlan | ChatStreamPlan:
    """检索 + 分支判断；返回固定文案或流式生成计划（供同步 run 与 SSE 共用）。"""
    cfg = LlmRuntimeConfig.model_validate(llm or {})
    raw_m = llm.get("model") if isinstance(llm.get("model"), str) else None
    api_model = merge_llm_model_name_sources(raw_m, (cfg.model or "").strip() or None) or (cfg.model or "").strip() or "gpt-4o-mini"

    if cfg.provider == "ollama":
        root = resolve_ollama_root_url(cfg)
        if not root:
            return ChatFixedPlan(
                answer="未配置 Ollama 地址：请在模型预设中填写 Base URL（如 http://127.0.0.1:11434），或设置环境变量 OPENAI_BASE_URL。",
                sources=[],
            )
        client: Any = OllamaNativeHandle(base_url=root)
    else:
        client, err = build_async_openai_client(cfg)
        if client is None:
            return ChatFixedPlan(answer=err or "无法初始化模型客户端。", sources=[])

    q = (query or "").strip()
    items = kb_items or []
    allow_general = bool(allow_llm_without_kb)
    hist = list(chat_history or [])
    if not q:
        return ChatFixedPlan(answer="问题为空。", sources=[])

    chosen_ctx: str | None = None
    chosen_sources: list[dict[str, Any]] = []
    weak_fallback = False
    last_nonempty_ctx: str | None = None
    last_nonempty_sources: list[dict[str, Any]] = []
    last_weak = False

    for item in items:
        tid, kid, name = item["tenant_id"], item["kb_id"], item["kb_name"]
        req = RetrievalRequest(
            tenant_id=tid,
            kb_id=kid,
            query=q,
            top_k=8,
            expand_neighbor_chunks=2,
        )
        resp = await retrieval.retrieve(req)
        candidates = resp.result.candidates[:12]
        if not candidates:
            continue

        parts: list[str] = []
        sources: list[dict[str, Any]] = []
        for i, c in enumerate(candidates):
            parts.append(f"[片段{i + 1}] (document_id={c.document_id}, chunk_id={c.chunk_id})\n{c.text}")
            sources.append(
                {
                    "kb_id": kid,
                    "kb_name": name,
                    "chunk_id": c.chunk_id,
                    "document_id": c.document_id,
                    "text": c.text[:2000],
                    "score": c.score,
                }
            )
        ctx = "\n\n".join(parts)
        last_nonempty_ctx, last_nonempty_sources = ctx, sources
        last_weak = not _score_ok(candidates)

        verdict = await _judge_sufficient(client, cfg, api_model, q, ctx)
        if verdict is True:
            ok = True
        elif verdict is False:
            ok = False
        else:
            ok = _score_ok(candidates)
        if ok:
            chosen_ctx, chosen_sources = ctx, sources
            weak_fallback = False
            break

    if chosen_ctx is None:
        if last_nonempty_ctx:
            chosen_ctx, chosen_sources = last_nonempty_ctx, last_nonempty_sources
            weak_fallback = last_weak or True
        elif allow_general:
            return ChatStreamPlan(
                client=client,
                cfg=cfg,
                api_model=api_model,
                query=q,
                sources=[],
                mode="general",
                system_prompt_rag=system_prompt_rag,
                system_prompt_no_kb=system_prompt_no_kb,
                chat_history=hist,
            )
        else:
            return ChatFixedPlan(
                answer="未在已配置的知识库中检索到与问题相关的片段，请尝试调整问题或检查知识库内容。",
                sources=[],
            )

    assert chosen_ctx is not None
    return ChatStreamPlan(
        client=client,
        cfg=cfg,
        api_model=api_model,
        query=q,
        sources=chosen_sources,
        mode="rag",
        system_prompt_rag=system_prompt_rag,
        system_prompt_no_kb=system_prompt_no_kb,
        context=chosen_ctx,
        weak_match=weak_fallback,
        chat_history=hist,
    )


def build_chat_graph(retrieval: RetrievalApplicationService):
    async def run_rag(state: ChatGraphState) -> dict[str, Any]:
        pr = state.get("system_prompt_rag") or DEFAULT_PROMPT_RAG
        pn = state.get("system_prompt_no_kb") or DEFAULT_PROMPT_NO_KB
        plan = await build_chat_plan(
            retrieval,
            kb_items=state.get("kb_items") or [],
            query=(state.get("query") or "").strip(),
            llm=state.get("llm") or {},
            allow_llm_without_kb=bool(state.get("allow_llm_without_kb")),
            system_prompt_rag=pr,
            system_prompt_no_kb=pn,
            chat_history=state.get("chat_history") or [],
        )
        if isinstance(plan, ChatFixedPlan):
            return {"answer": plan.answer, "sources": plan.sources}
        acc: list[str] = []
        async for piece in iterate_chat_stream(plan):
            acc.append(piece)
        return {"answer": "".join(acc).strip(), "sources": plan.sources}

    g = StateGraph(ChatGraphState)
    g.add_node("rag", run_rag)
    g.add_edge(START, "rag")
    g.add_edge("rag", END)
    return g.compile()
