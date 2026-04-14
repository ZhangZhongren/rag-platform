from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import (
    get_document_index_service,
    get_document_repository,
    get_knowledge_base_repository,
)
from app.api.schemas.documents import DocumentDetailOut, DocumentDraftPatch, DocumentSummaryOut, VectorSyncResponse
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.modules.ingestion.application.document_index_service import DocumentIndexService

router = APIRouter(tags=["documents"])


@router.get(
    "/tenants/{tenant_id}/knowledge-bases/{kb_id}/documents",
    response_model=list[DocumentSummaryOut],
)
async def list_documents(
    tenant_id: str,
    kb_id: str,
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    doc_repo: DocumentRepository = Depends(get_document_repository),
) -> list[DocumentSummaryOut]:
    kb = await kb_repo.get(kb_id)
    if kb is None or kb.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="知识库不存在")
    rows = await doc_repo.list_by_kb(tenant_id=tenant_id, kb_id=kb_id)
    return [DocumentSummaryOut.model_validate(r) for r in rows]


@router.get("/documents/{document_id}", response_model=DocumentDetailOut)
async def get_document(
    document_id: str,
    doc_repo: DocumentRepository = Depends(get_document_repository),
) -> DocumentDetailOut:
    row = await doc_repo.get(document_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档不存在")
    return DocumentDetailOut.model_validate(row)


@router.patch("/documents/{document_id}/draft", response_model=DocumentDetailOut)
async def patch_document_draft(
    document_id: str,
    body: DocumentDraftPatch,
    doc_repo: DocumentRepository = Depends(get_document_repository),
) -> DocumentDetailOut:
    row = await doc_repo.get(document_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档不存在")
    updated = await doc_repo.save_draft(
        document_id,
        draft_content=body.draft_content,
        status="PARSED",
        clear_vector_sync=True,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档不存在")
    return DocumentDetailOut.model_validate(updated)


@router.post("/documents/{document_id}/sync-vector", response_model=VectorSyncResponse)
async def sync_document_vector(
    document_id: str,
    service: DocumentIndexService = Depends(get_document_index_service),
) -> VectorSyncResponse:
    try:
        result = await service.sync_to_vector(document_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return VectorSyncResponse(
        document_id=str(result["document_id"]),
        chunk_count=int(result["chunk_count"]),
        embedding_dimension=int(result["embedding_dimension"]),
        duration_ms=float(result["duration_ms"]),
    )


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: str,
    doc_repo: DocumentRepository = Depends(get_document_repository),
    index_service: DocumentIndexService = Depends(get_document_index_service),
) -> None:
    row = await doc_repo.get(document_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="文档不存在")
    await index_service.purge_document_vectors(document_id)
    await doc_repo.delete_by_id(document_id)
