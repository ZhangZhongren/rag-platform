from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ChatConversation(Base):
    __tablename__ = "chat_conversation"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("app_user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, default="新对话")
    tenant_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kb_id: Mapped[str] = mapped_column(String(36), nullable=False)
    llm_model: Mapped[str] = mapped_column(String(128), nullable=False, default="gpt-4o-mini")
    kb_ids_json: Mapped[str | None] = mapped_column(Text(), nullable=True)
    llm_config_json: Mapped[str | None] = mapped_column(Text(), nullable=True)
    model_preset_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("rag_model_preset.id", ondelete="SET NULL"),
        nullable=True,
    )
    allow_llm_without_kb: Mapped[bool] = mapped_column(Boolean(), nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
