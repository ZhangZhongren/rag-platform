from __future__ import annotations

from typing import Any

from app.modules.chat.graph import (
    ChatFixedPlan,
    ChatStreamPlan,
    KbQueueItem,
    build_chat_graph,
    build_chat_plan,
)
from app.modules.chat.llm_config import LlmRuntimeConfig
from app.modules.chat.system_prompt_defaults import DEFAULT_PROMPT_NO_KB, DEFAULT_PROMPT_RAG
from app.modules.retrieval.application.services import RetrievalApplicationService


class ChatWorkflowService:
    """基于 LangGraph 的多知识库顺序检索 + 充分性判断 + 生成（每个实例绑定一个 RetrievalApplicationService）。"""

    def __init__(self, retrieval: RetrievalApplicationService) -> None:
        self._retrieval = retrieval
        self._graph = build_chat_graph(retrieval)

    async def plan_chat(
        self,
        *,
        kb_items: list[KbQueueItem],
        query: str,
        llm: LlmRuntimeConfig | dict[str, Any],
        allow_llm_without_kb: bool = False,
        system_prompt_rag: str | None = None,
        system_prompt_no_kb: str | None = None,
        chat_history: list[dict[str, str]] | None = None,
    ) -> ChatFixedPlan | ChatStreamPlan:
        llm_dict = llm if isinstance(llm, dict) else llm.model_dump()
        return await build_chat_plan(
            self._retrieval,
            kb_items=kb_items,
            query=query,
            llm=llm_dict,
            allow_llm_without_kb=allow_llm_without_kb,
            system_prompt_rag=system_prompt_rag or DEFAULT_PROMPT_RAG,
            system_prompt_no_kb=system_prompt_no_kb or DEFAULT_PROMPT_NO_KB,
            chat_history=chat_history or [],
        )

    async def run(
        self,
        *,
        kb_items: list[KbQueueItem],
        query: str,
        llm: LlmRuntimeConfig | dict[str, Any],
        allow_llm_without_kb: bool = False,
        system_prompt_rag: str | None = None,
        system_prompt_no_kb: str | None = None,
        chat_history: list[dict[str, str]] | None = None,
    ) -> tuple[str, list[dict[str, Any]]]:
        llm_dict = llm if isinstance(llm, dict) else llm.model_dump()
        out: dict[str, Any] = await self._graph.ainvoke(
            {
                "kb_items": kb_items,
                "query": query,
                "llm": llm_dict,
                "allow_llm_without_kb": allow_llm_without_kb,
                "system_prompt_rag": system_prompt_rag or DEFAULT_PROMPT_RAG,
                "system_prompt_no_kb": system_prompt_no_kb or DEFAULT_PROMPT_NO_KB,
                "chat_history": chat_history or [],
            }
        )
        answer = str(out.get("answer") or "")
        sources = out.get("sources") or []
        if not isinstance(sources, list):
            sources = []
        return answer, sources
