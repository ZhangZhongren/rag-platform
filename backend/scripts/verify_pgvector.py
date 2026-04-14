"""轻量验证：目标库已装 pgvector、动态表创建 / upsert / 向量检索可用。

不加载 BGE，使用 hash embedding 固定维度，便于 CI 与快速联调。

用法（已 alembic upgrade head；可在仓库根目录或 backend 目录执行）：

    python backend/scripts/verify_pgvector.py
    cd backend && uv run python scripts/verify_pgvector.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

import asyncio
import json
from uuid import uuid4

from sqlalchemy import text

from app.db.bootstrap import ensure_database_schema
from app.db.session import SessionLocal, prepare_session
from app.libs.doc_models import ChunkDocument, ChunkMetadata
from app.modules.ingestion.infrastructure.embedding_adapters.hash_embedding_adapter import (
    HashEmbeddingAdapter,
)
from app.modules.ingestion.infrastructure.vector_store_adapters.pgvector_adapter import (
    PgvectorAdapter,
)


async def _check_extension(session) -> bool:
    r = await session.execute(
        text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
    )
    return r.scalar_one_or_none() is not None


async def main() -> None:
    await ensure_database_schema()
    tenant_id = f"vtenant-{uuid4().hex[:8]}"
    kb_id = f"vkb-{uuid4().hex[:8]}"
    doc_id = f"vdoc-{uuid4().hex[:8]}"

    async with SessionLocal() as session:
        await prepare_session(session)
        if not await _check_extension(session):
            raise SystemExit(
                "未检测到 pgvector 扩展。请先在该库执行迁移（含 CREATE EXTENSION vector），"
                "或使用带 pgvector 的 Postgres 镜像。"
            )

        embedder = HashEmbeddingAdapter()
        dim = 64
        batch = await embedder.embed(
            ["pgvector 联调探测句"],
            config={"dimension": dim},
            task_type="passage",
        )
        chunk = ChunkDocument(
            tenant_id=tenant_id,
            kb_id=kb_id,
            document_id=doc_id,
            chunk_id=str(uuid4()),
            ordinal=1,
            text="pgvector 联调探测句",
            metadata=ChunkMetadata(
                source_uri="verify://local",
                filename="verify.txt",
                attributes={"probe": True},
            ),
        )

        store = PgvectorAdapter(session)
        index_cfg = {
            "table_name_template": "kb_{tenant_id}_{kb_id}_embeddings",
            "tenant_id": tenant_id,
            "kb_id": kb_id,
            "dimension": dim,
        }
        await store.create_index(index_cfg)
        await store.upsert([chunk], batch.vectors, index_cfg)

        qbatch = await embedder.embed(
            ["pgvector 联调探测句"],
            config={"dimension": dim},
            task_type="query",
        )
        hits = await store.search(
            query_vector=qbatch.vectors[0],
            search_config={
                **index_cfg,
                "top_k": 3,
                "filters": {},
            },
        )
        await session.commit()

    print(json.dumps({"ok": True, "hit_count": len(hits), "top_score": hits[0].score if hits else None}, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
