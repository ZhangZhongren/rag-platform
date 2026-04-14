from __future__ import annotations

import json
import re
from contextlib import asynccontextmanager
from typing import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.libs.doc_models import ChunkDocument, RetrievalCandidate
from app.libs.vector_db_connection import (
    get_cached_vector_engine,
    vector_async_dsn_from_params,
    vector_schema_from_params,
)
from app.modules.ingestion.interfaces.vector_store import (
    DeleteResult,
    IndexHandle,
    UpsertResult,
    VectorStoreAdapter,
)


class PgvectorAdapter(VectorStoreAdapter):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._settings = get_settings()

    @asynccontextmanager
    async def _vector_session(
        self,
        config: dict[str, object],
    ) -> AsyncIterator[tuple[AsyncSession, str]]:
        """独立向量库连接或回退到当前请求主库 Session。"""
        default_schema = self._settings.postgres.db_schema
        schema = vector_schema_from_params(config, default_schema)
        dsn = vector_async_dsn_from_params(config)
        if dsn is None:
            await self._session.execute(text(f'SET search_path TO "{schema}", public'))
            yield self._session, schema
            return
        engine = get_cached_vector_engine(dsn)
        factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
        async with factory() as session:
            await session.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            await session.execute(text(f'SET search_path TO "{schema}", public'))
            try:
                yield session, schema
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def create_index(self, index_config: dict[str, object]) -> IndexHandle:
        table_name = self._table_name(index_config)
        dimension = int(index_config["dimension"])
        schema_out = self._settings.postgres.db_schema
        async with self._vector_session(index_config) as (session, schema):
            schema_out = schema
            await session.execute(
                text(
                    f'''
                    CREATE TABLE IF NOT EXISTS "{schema}"."{table_name}" (
                        chunk_id VARCHAR(36) PRIMARY KEY,
                        document_id VARCHAR(36) NOT NULL,
                        ordinal INTEGER NOT NULL,
                        content TEXT NOT NULL,
                        metadata JSONB NOT NULL DEFAULT '{{}}'::jsonb,
                        embedding vector({dimension}) NOT NULL,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
                    )
                    '''
                )
            )
            await session.execute(
                text(
                    f'CREATE INDEX IF NOT EXISTS "ix_{table_name}_document_id" '
                    f'ON "{schema}"."{table_name}" (document_id)'
                )
            )
        return IndexHandle(
            index_name=f"{schema_out}.{table_name}",
            backend="pgvector",
            metadata={"dimension": dimension},
        )

    async def upsert(
        self,
        chunks: list[ChunkDocument],
        vectors: list[list[float]],
        index_config: dict[str, object],
    ) -> UpsertResult:
        table_name = self._table_name(index_config)
        schema_out = self._settings.postgres.db_schema
        async with self._vector_session(index_config) as (session, schema):
            schema_out = schema
            statement = text(
                f'''
                INSERT INTO "{schema}"."{table_name}" (
                    chunk_id,
                    document_id,
                    ordinal,
                    content,
                    metadata,
                    embedding,
                    updated_at
                )
                VALUES (
                    :chunk_id,
                    :document_id,
                    :ordinal,
                    :content,
                    CAST(:metadata AS jsonb),
                    CAST(:embedding AS vector),
                    now()
                )
                ON CONFLICT (chunk_id) DO UPDATE
                SET document_id = EXCLUDED.document_id,
                    ordinal = EXCLUDED.ordinal,
                    content = EXCLUDED.content,
                    metadata = EXCLUDED.metadata,
                    embedding = EXCLUDED.embedding,
                    updated_at = now()
                '''
            )
            for chunk, vector in zip(chunks, vectors, strict=True):
                await session.execute(
                    statement,
                    {
                        "chunk_id": chunk.chunk_id,
                        "document_id": chunk.document_id,
                        "ordinal": chunk.ordinal,
                        "content": chunk.text,
                        "metadata": json.dumps(chunk.metadata.model_dump()),
                        "embedding": self._vector_literal(vector),
                    },
                )
        return UpsertResult(
            index_name=f"{schema_out}.{table_name}",
            row_count=len(chunks),
            metadata={},
        )

    async def search(
        self,
        query_vector: list[float],
        search_config: dict[str, object],
    ) -> list[RetrievalCandidate]:
        table_name = self._table_name(search_config)
        filters = json.dumps(search_config.get("filters", {}))
        top_k = int(search_config.get("top_k", 5))

        rows: list = []
        async with self._vector_session(search_config) as (session, schema):
            exists = await session.execute(
                text("SELECT to_regclass(:qualified_name)"),
                {"qualified_name": f'{schema}.{table_name}'},
            )
            if exists.scalar_one_or_none() is None:
                return []

            statement = text(
                f'''
                SELECT
                    chunk_id,
                    document_id,
                    content,
                    metadata,
                    1 - (embedding <=> CAST(:embedding AS vector)) AS score
                FROM "{schema}"."{table_name}"
                WHERE (
                    CAST(:filters AS jsonb) = '{{}}'::jsonb
                    OR metadata @> CAST(:filters AS jsonb)
                )
                ORDER BY embedding <=> CAST(:embedding AS vector)
                LIMIT :top_k
                '''
            )
            result = await session.execute(
                statement,
                {
                    "embedding": self._vector_literal(query_vector),
                    "filters": filters,
                    "top_k": top_k,
                },
            )
            rows = result.mappings().all()
        return [
            RetrievalCandidate(
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                text=row["content"],
                score=float(row["score"]),
                metadata=dict(row["metadata"] or {}),
            )
            for row in rows
        ]

    async def delete(
        self,
        filter_expression: dict[str, object],
        index_config: dict[str, object],
    ) -> DeleteResult:
        table_name = self._table_name(index_config)
        deleted = 0
        async with self._vector_session(index_config) as (session, schema):
            if set(filter_expression.keys()) == {"document_id"}:
                statement = text(
                    f'''
                    DELETE FROM "{schema}"."{table_name}"
                    WHERE document_id = :document_id
                    '''
                )
                result = await session.execute(
                    statement,
                    {"document_id": str(filter_expression["document_id"])},
                )
            else:
                statement = text(
                    f'''
                    DELETE FROM "{schema}"."{table_name}"
                    WHERE metadata @> CAST(:filters AS jsonb)
                    '''
                )
                result = await session.execute(
                    statement,
                    {"filters": json.dumps(filter_expression)},
                )
            deleted = result.rowcount or 0
        return DeleteResult(
            deleted_count=deleted,
            metadata={},
        )

    def _table_name(self, config: dict[str, object]) -> str:
        template = str(config.get("table_name_template", "kb_{tenant_id}_{kb_id}_embeddings"))
        raw_name = template.format(
            tenant_id=str(config.get("tenant_id", "unknown")),
            kb_id=str(config.get("kb_id", "unknown")),
        )
        sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", raw_name).lower()
        if sanitized and sanitized[0].isdigit():
            sanitized = f"kb_{sanitized}"
        return sanitized[:55]

    def _vector_literal(self, vector: list[float]) -> str:
        return "[" + ",".join(f"{value:.12f}" for value in vector) + "]"
