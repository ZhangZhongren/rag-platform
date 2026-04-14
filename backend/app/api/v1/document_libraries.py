from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import (
    get_document_index_service,
    get_document_library_repository,
    get_document_repository,
    get_knowledge_base_repository,
)
from app.modules.ingestion.application.document_index_service import DocumentIndexService
from app.api.schemas.document_libraries import DocumentLibraryCreate, DocumentLibraryOut
from app.api.schemas.documents import DocumentSummaryOut
from app.db.repositories.document_library_repository import DocumentLibraryRepository
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.knowledge_base_repository import KnowledgeBaseRepository

router = APIRouter(tags=["document-libraries"])


@router.get(
    "/tenants/{tenant_id}/document-libraries",
    response_model=list[DocumentLibraryOut],
)
async def list_document_libraries(
    tenant_id: str,
    repo: DocumentLibraryRepository = Depends(get_document_library_repository),
) -> list[DocumentLibraryOut]:
    rows = await repo.list_by_tenant(tenant_id)
    return [DocumentLibraryOut.model_validate(r) for r in rows]


@router.post(
    "/tenants/{tenant_id}/document-libraries",
    response_model=DocumentLibraryOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_document_library(
    tenant_id: str,
    body: DocumentLibraryCreate,
    repo: DocumentLibraryRepository = Depends(get_document_library_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
) -> DocumentLibraryOut:
    kb = await kb_repo.get(body.kb_id)
    if kb is None or kb.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="知识库不存在")
    row = await repo.create(
        tenant_id=tenant_id,
        kb_id=body.kb_id,
        name=body.name.strip(),
        description=body.description,
    )
    return DocumentLibraryOut.model_validate(row)


@router.delete("/tenants/{tenant_id}/document-libraries/{library_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document_library(
    tenant_id: str,
    library_id: str,
    repo: DocumentLibraryRepository = Depends(get_document_library_repository),
    doc_repo: DocumentRepository = Depends(get_document_repository),
    index_service: DocumentIndexService = Depends(get_document_index_service),
) -> None:
    lib = await repo.get(library_id)
    if lib is None or lib.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档库不存在")
    docs = await doc_repo.list_by_library(tenant_id=tenant_id, library_id=library_id)
    for d in docs:
        await index_service.purge_document_vectors(d.id)
    await repo.delete(library_id)


@router.get(
    "/tenants/{tenant_id}/document-libraries/{library_id}/documents",
    response_model=list[DocumentSummaryOut],
)
async def list_documents_in_library(
    tenant_id: str,
    library_id: str,
    lib_repo: DocumentLibraryRepository = Depends(get_document_library_repository),
    doc_repo: DocumentRepository = Depends(get_document_repository),
) -> list[DocumentSummaryOut]:
    lib = await lib_repo.get(library_id)
    if lib is None or lib.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档库不存在")
    rows = await doc_repo.list_by_library(tenant_id=tenant_id, library_id=library_id)
    return [DocumentSummaryOut.model_validate(r) for r in rows]
