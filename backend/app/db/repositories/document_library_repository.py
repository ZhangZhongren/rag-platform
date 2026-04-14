from __future__ import annotations

from sqlalchemy import Select, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.document_library import DocumentLibrary
from app.db.repositories.base import SQLAlchemyRepository


class DocumentLibraryRepository(SQLAlchemyRepository):
    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get(self, library_id: str) -> DocumentLibrary | None:
        stmt: Select[tuple[DocumentLibrary]] = select(DocumentLibrary).where(DocumentLibrary.id == library_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_for_tenant_kb(
        self,
        library_id: str,
        *,
        tenant_id: str,
        kb_id: str,
    ) -> DocumentLibrary | None:
        stmt: Select[tuple[DocumentLibrary]] = select(DocumentLibrary).where(
            DocumentLibrary.id == library_id,
            DocumentLibrary.tenant_id == tenant_id,
            DocumentLibrary.kb_id == kb_id,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_by_tenant(self, tenant_id: str) -> list[DocumentLibrary]:
        stmt: Select[tuple[DocumentLibrary]] = (
            select(DocumentLibrary)
            .where(DocumentLibrary.tenant_id == tenant_id)
            .order_by(DocumentLibrary.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def create(
        self,
        *,
        tenant_id: str,
        kb_id: str,
        name: str,
        description: str | None = None,
    ) -> DocumentLibrary:
        entity = DocumentLibrary(
            tenant_id=tenant_id,
            kb_id=kb_id,
            name=name,
            description=description,
        )
        self.session.add(entity)
        await self.session.flush()
        return entity

    async def delete(self, library_id: str) -> bool:
        res = await self.session.execute(delete(DocumentLibrary).where(DocumentLibrary.id == library_id))
        return (res.rowcount or 0) > 0
