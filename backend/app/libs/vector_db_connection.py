"""向量库（pgvector）连接：从流水线 indexing.parameters 解析独立库连接，或回退到应用默认 Postgres。"""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import quote_plus

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

_ENGINE_CACHE: dict[str, AsyncEngine] = {}


def vector_async_dsn_from_params(params: dict[str, Any]) -> str | None:
    """若配置了 pgvector_host 则返回独立异步 DSN，否则使用应用主库（由调用方决定）。"""
    host = str(params.get("pgvector_host") or "").strip()
    if not host:
        return None
    try:
        port = int(params.get("pgvector_port") or 5432)
    except (TypeError, ValueError):
        port = 5432
    user = str(params.get("pgvector_user") or "postgres")
    password = str(params.get("pgvector_password") or "")
    database = str(params.get("pgvector_database") or "postgres")
    user_q = quote_plus(user)
    pass_q = quote_plus(password)
    return f"postgresql+asyncpg://{user_q}:{pass_q}@{host}:{port}/{database}"


def vector_schema_from_params(params: dict[str, Any], default_schema: str) -> str:
    s = str(params.get("pgvector_schema") or "").strip()
    return s if s else default_schema


def get_cached_vector_engine(dsn: str) -> AsyncEngine:
    if dsn not in _ENGINE_CACHE:
        _ENGINE_CACHE[dsn] = create_async_engine(
            dsn,
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=5,
        )
    return _ENGINE_CACHE[dsn]


def _probe_milvus_sync(params: dict[str, Any]) -> bool:
    try:
        from pymilvus import connections, utility  # type: ignore[import-not-found]
    except Exception:
        return False
    host = str(params.get("milvus_host") or "").strip() or "127.0.0.1"
    try:
        port = str(int(params.get("milvus_port") or 19530))
    except (TypeError, ValueError):
        port = "19530"
    alias = "probe_milvus_tmp"
    try:
        try:
            if connections.has_connection(alias):
                connections.disconnect(alias)
        except Exception:
            pass
        kwargs: dict[str, Any] = {"alias": alias, "host": host, "port": port}
        user = str(params.get("milvus_user") or "").strip()
        if user:
            kwargs["user"] = user
        password = str(params.get("milvus_password") or "")
        if password:
            kwargs["password"] = password
        db = str(params.get("milvus_database") or "").strip()
        if db and db != "default":
            kwargs["db_name"] = db
        connections.connect(**kwargs)
        utility.list_collections(using=alias, timeout=2)
        return True
    except Exception:
        return False
    finally:
        try:
            connections.disconnect(alias)
        except Exception:
            pass


async def probe_vector_store_async(
    indexing_parameters: dict[str, Any],
    *,
    provider: str = "pgvector",
    timeout_seconds: float = 2.5,
) -> bool:
    """按 indexing 模块 provider 探测：pgvector 走 Postgres；milvus 走 pymilvus。"""
    p = str(provider or "pgvector").lower()
    if p == "milvus":
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(_probe_milvus_sync, dict(indexing_parameters)),
                timeout=timeout_seconds,
            )
        except Exception:
            return False

    settings = get_settings()
    default_schema = settings.postgres.db_schema
    dsn = vector_async_dsn_from_params(indexing_parameters)
    schema = vector_schema_from_params(indexing_parameters, default_schema)

    async def _run(session: AsyncSession) -> None:
        await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await session.execute(text(f'SET search_path TO "{schema}", public'))
        await session.execute(text("SELECT 1"))

    try:
        if dsn is None:
            from app.db.session import SessionLocal, prepare_session

            async with SessionLocal() as session:
                await prepare_session(session)
                await asyncio.wait_for(_run(session), timeout=timeout_seconds)
                await session.commit()
        else:
            engine = get_cached_vector_engine(dsn)
            factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
            async with factory() as session:
                await asyncio.wait_for(_run(session), timeout=timeout_seconds)
                await session.commit()
        return True
    except Exception:
        return False
