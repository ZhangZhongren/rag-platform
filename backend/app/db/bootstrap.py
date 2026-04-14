from __future__ import annotations

import os
from pathlib import Path

from sqlalchemy import text

from app.core.config import get_settings
from app.db.base import Base
from app.db.models import (  # noqa: F401
    ChatConversation,
    ChatFeedback,
    ChatMessage,
    Chunk,
    ConfigInstance,
    Document,
    DocumentLibrary,
    IngestionTask,
    KnowledgeBase,
    RetrievalLog,
    Tenant,
    User,
)
import logging

from app.core.security import hash_password

logger = logging.getLogger(__name__)
from app.db.repositories.user_repository import UserRepository
from app.db.session import SessionLocal, engine, prepare_session


def upgrade_database_to_head() -> None:
    """将当前连接库升级到最新 Alembic revision（幂等）。从任意工作目录均可调用。"""
    from alembic import command
    from alembic.config import Config

    backend_root = Path(__file__).resolve().parent.parent.parent
    previous = os.getcwd()
    try:
        os.chdir(backend_root)
        cfg = Config(str(backend_root / "alembic.ini"))
        command.upgrade(cfg, "head")
    finally:
        os.chdir(previous)


async def ensure_database_schema() -> None:
    settings = get_settings()
    async with engine.begin() as connection:
        await connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{settings.postgres.db_schema}"'))


async def ensure_metadata_tables() -> None:
    await ensure_database_schema()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


async def ensure_bootstrap_admin_user() -> None:
    """若配置了 AUTH_BOOTSTRAP_*：库中无用户时创建管理员；可选将已存在同名用户的密码同步为 .env 中的值。"""
    settings = get_settings()
    bu, bp = settings.auth.bootstrap_username, settings.auth.bootstrap_password
    if not bu or not bp:
        return
    async with SessionLocal() as session:
        await prepare_session(session)
        repo = UserRepository(session)
        try:
            count = await repo.count()
            if count == 0:
                await repo.create(
                    username=bu,
                    password_hash=hash_password(bp),
                    role="admin",
                    is_active=True,
                )
                logger.info("已根据 AUTH_BOOTSTRAP_* 创建首个管理员用户: %s", bu)
            elif settings.auth.bootstrap_sync_password:
                existing = await repo.get_by_username(bu)
                if existing is not None:
                    existing.password_hash = hash_password(bp)
                    logger.info("已根据 AUTH_BOOTSTRAP_SYNC_PASSWORD 更新用户密码: %s", bu)
                else:
                    logger.warning(
                        "AUTH_BOOTSTRAP_SYNC_PASSWORD 已开启，但不存在用户名为 %s 的账号，跳过同步",
                        bu,
                    )
                    return
            else:
                return
            await session.commit()
        except Exception:
            await session.rollback()
            raise
