from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document import Document
from app.db.repositories.base import SQLAlchemyRepository


class DocumentRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def create(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        source_uri: str,
        filename: str,
        mime_type: str,
        status: str = "PENDING",
        library_id: str | None = None,
    ) -> Document:
        entity = Document(
            tenant_id=tenant_id,
            kb_id=kb_id,
            library_id=library_id,
            source_uri=source_uri,
            filename=filename,
            mime_type=mime_type,
            status=status,
        )
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def get(self, document_id: str) -> Document | None:
        stmt: Select[tuple[Document]] = select(Document).where(Document.id == document_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def update_status(self, document_id: str, status: str) -> Document | None:
        entity = await self.get(document_id)
        if entity is None:
            return None
        entity.status = status
        await self.session.flush()
        return entity

    async def list_by_kb(self, *, tenant_id: str, kb_id: str) -> list[Document]:
        stmt: Select[tuple[Document]] = (
            select(Document)
            .where(Document.tenant_id == tenant_id, Document.kb_id == kb_id)
            .order_by(Document.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_by_library(self, *, tenant_id: str, library_id: str) -> list[Document]:
        stmt: Select[tuple[Document]] = (
            select(Document)
            .where(
                Document.tenant_id == tenant_id,
                Document.library_id == library_id,
            )
            .order_by(Document.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def save_draft(
        self,
        document_id: str,
        *,
        draft_content: dict,
        status: str | None = None,
        clear_vector_sync: bool = True,
    ) -> Document | None:
        entity = await self.get(document_id)
        if entity is None:
            return None
        entity.draft_content = draft_content
        if clear_vector_sync:
            entity.vector_synced_at = None
        if status is not None:
            entity.status = status
        await self.session.flush()
        return entity

    async def mark_indexed(self, document_id: str) -> Document | None:
        entity = await self.get(document_id)
        if entity is None:
            return None
        entity.status = "INDEXED"
        entity.vector_synced_at = datetime.now(timezone.utc)
        await self.session.flush()
        return entity

    async def delete_by_id(self, document_id: str) -> bool:
        entity = await self.get(document_id)
        if entity is None:
            return False
        await self.session.delete(entity)
        await self.session.flush()
        return True

