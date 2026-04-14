from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class User(Base):
    __tablename__ = "app_user"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    """admin：系统管理员；user：普通用户"""
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    rag_default_kb_ids_json: Mapped[str | None] = mapped_column(Text(), nullable=True)
    rag_default_model_preset_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("rag_model_preset.id", ondelete="SET NULL"),
        nullable=True,
    )
    rag_default_system_prompt_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("rag_system_prompt.id", ondelete="SET NULL"),
        nullable=True,
    )
