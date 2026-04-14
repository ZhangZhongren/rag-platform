from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.chat_conversation import ChatConversation
from app.db.models.chat_feedback import ChatFeedback
from app.db.models.chat_message import ChatMessage
from app.db.repositories.base import SQLAlchemyRepository


class ChatRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def list_conversations_for_tenant(self, tenant_id: str) -> list[ChatConversation]:
        stmt = select(ChatConversation).where(ChatConversation.tenant_id == tenant_id)
        r = await self.session.execute(stmt)
        return list(r.scalars().all())

    async def list_conversations(self, user_id: str, limit: int = 100) -> list[ChatConversation]:
        stmt = (
            select(ChatConversation)
            .where(ChatConversation.user_id == user_id)
            .order_by(ChatConversation.updated_at.desc())
            .limit(limit)
        )
        r = await self.session.execute(stmt)
        return list(r.scalars().all())

    async def get_conversation(self, conversation_id: str, user_id: str) -> ChatConversation | None:
        stmt: Select[tuple[ChatConversation]] = select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def create_conversation(
        self,
        *,
        user_id: str,
        tenant_id: str,
        kb_id: str,
        llm_model: str,
        kb_ids_json: str,
        llm_config_json: str,
        title: str = "新对话",
        model_preset_id: str | None = None,
        allow_llm_without_kb: bool = False,
    ) -> ChatConversation:
        row = ChatConversation(
            user_id=user_id,
            tenant_id=tenant_id,
            kb_id=kb_id,
            llm_model=llm_model,
            kb_ids_json=kb_ids_json,
            llm_config_json=llm_config_json,
            title=title,
            model_preset_id=model_preset_id,
            allow_llm_without_kb=allow_llm_without_kb,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def update_conversation_meta(
        self,
        conversation_id: str,
        user_id: str,
        *,
        title: str | None = None,
        tenant_id: str | None = None,
        kb_id: str | None = None,
        llm_model: str | None = None,
        kb_ids_json: str | None = None,
        llm_config_json: str | None = None,
        model_preset_id: str | None = None,
        clear_model_preset_id: bool = False,
        allow_llm_without_kb: bool | None = None,
    ) -> None:
        values: dict[str, Any] = {"updated_at": datetime.now(tz=UTC)}
        if title is not None:
            values["title"] = title
        if tenant_id is not None:
            values["tenant_id"] = tenant_id
        if kb_id is not None:
            values["kb_id"] = kb_id
        if llm_model is not None:
            values["llm_model"] = llm_model
        if kb_ids_json is not None:
            values["kb_ids_json"] = kb_ids_json
        if llm_config_json is not None:
            values["llm_config_json"] = llm_config_json
        if clear_model_preset_id:
            values["model_preset_id"] = None
        elif model_preset_id is not None:
            values["model_preset_id"] = model_preset_id
        if allow_llm_without_kb is not None:
            values["allow_llm_without_kb"] = allow_llm_without_kb
        await self.session.execute(
            update(ChatConversation)
            .where(ChatConversation.id == conversation_id, ChatConversation.user_id == user_id)
            .values(**values)
        )

    async def touch_conversation(self, conversation_id: str) -> None:
        await self.session.execute(
            update(ChatConversation)
            .where(ChatConversation.id == conversation_id)
            .values(updated_at=datetime.now(tz=UTC))
        )

    async def delete_conversation(self, conversation_id: str, user_id: str) -> bool:
        stmt = delete(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user_id,
        )
        r = await self.session.execute(stmt)
        return r.rowcount > 0

    async def delete_conversation_by_id(self, conversation_id: str) -> bool:
        """系统侧删除（如知识库删除后无可用知识库的对话），不校验 user_id。"""
        stmt = delete(ChatConversation).where(ChatConversation.id == conversation_id)
        r = await self.session.execute(stmt)
        return (r.rowcount or 0) > 0

    async def list_messages(self, conversation_id: str) -> list[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.created_at.asc())
        )
        r = await self.session.execute(stmt)
        return list(r.scalars().all())

    async def add_message(
        self,
        *,
        conversation_id: str,
        role: str,
        content: str,
        sources: list[dict[str, Any]] | None = None,
        liked: bool | None = None,
    ) -> ChatMessage:
        sj = json.dumps(sources, ensure_ascii=False) if sources is not None else None
        row = ChatMessage(
            conversation_id=conversation_id,
            role=role,
            content=content,
            sources_json=sj,
            liked=liked if role == "assistant" else None,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def get_message(self, message_id: str) -> ChatMessage | None:
        stmt = select(ChatMessage).where(ChatMessage.id == message_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def set_message_liked(self, message_id: str, user_id: str, liked: bool | None) -> bool:
        msg = await self.get_message(message_id)
        if msg is None:
            return False
        conv = await self.session.get(ChatConversation, msg.conversation_id)
        if conv is None or conv.user_id != user_id:
            return False
        if msg.role != "assistant":
            return False
        msg.liked = liked
        await self.session.flush()
        return True

    async def create_feedback(
        self,
        *,
        user_id: str,
        conversation_id: str,
        user_message_id: str,
        assistant_message_id: str,
        kb_id: str,
        kb_name: str,
        question: str,
        answer: str,
        sources_json: str | None,
        comment: str | None,
    ) -> ChatFeedback:
        row = ChatFeedback(
            user_id=user_id,
            conversation_id=conversation_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            kb_id=kb_id,
            kb_name=kb_name,
            question=question,
            answer=answer,
            sources_json=sources_json,
            comment=comment,
        )
        self.session.add(row)
        await self.session.flush()
        return row

    async def list_feedback(self, limit: int = 200) -> list[ChatFeedback]:
        stmt = select(ChatFeedback).order_by(ChatFeedback.created_at.desc()).limit(limit)
        r = await self.session.execute(stmt)
        return list(r.scalars().all())
