from __future__ import annotations

from sqlalchemy import Select, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.chunk import Chunk
from app.db.repositories.base import SQLAlchemyRepository
from app.libs.doc_models import ChunkDocument


class ChunkRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def replace_for_document(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        document_id: str,
        chunks: list[ChunkDocument],
    ) -> list[Chunk]:
        await self.session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        entities = [
            Chunk(
                id=chunk.chunk_id,
                tenant_id=tenant_id,
                kb_id=kb_id,
                document_id=document_id,
                ordinal=chunk.ordinal,
                content=chunk.text,
                status="READY",
            )
            for chunk in chunks
        ]
        self.session.add_all(entities)
        await self.session.flush()
        return entities

    async def list_for_document(self, document_id: str) -> list[Chunk]:
        stmt: Select[tuple[Chunk]] = (
            select(Chunk)
            .where(Chunk.document_id == document_id)
            .order_by(Chunk.ordinal.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get(self, chunk_id: str) -> Chunk | None:
        stmt: Select[tuple[Chunk]] = select(Chunk).where(Chunk.id == chunk_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_ordinal_window(
        self,
        *,
        document_id: str,
        center_ordinal: int,
        radius: int,
    ) -> list[Chunk]:
        """同一文档内，按 ordinal 取中心前后若干块（含中心），用于检索结果上下文扩展。"""
        if radius < 0:
            radius = 0
        lo = center_ordinal - radius
        hi = center_ordinal + radius
        stmt: Select[tuple[Chunk]] = (
            select(Chunk)
            .where(
                Chunk.document_id == document_id,
                Chunk.ordinal >= lo,
                Chunk.ordinal <= hi,
            )
            .order_by(Chunk.ordinal.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

