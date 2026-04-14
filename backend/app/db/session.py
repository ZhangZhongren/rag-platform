from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings


settings = get_settings()
engine = create_async_engine(
    settings.postgres.async_dsn,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = async_sessionmaker(
    bind=engine,
    expire_on_commit=False,
    autoflush=False,
    class_=AsyncSession,
)


async def prepare_session(session: AsyncSession) -> None:
    # pgvector 等扩展把类型装在 public；仅设 rag 会导致 SQL 里未限定的 vector 类型解析失败。
    schema = settings.postgres.db_schema
    await session.execute(text(f'SET search_path TO "{schema}", public'))


async def get_db_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        await prepare_session(session)
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
