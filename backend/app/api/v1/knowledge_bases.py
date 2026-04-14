from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_config_query_service,
    get_document_index_service,
    get_document_repository,
    get_knowledge_base_repository,
    get_session,
    get_tenant_repository,
    get_user_repository,
)
from app.api.schemas.tenants import KnowledgeBaseCreate, KnowledgeBaseOut
from app.db.models.config_instance import ConfigInstance
from app.db.models.retrieval_log import RetrievalLog
from app.db.repositories.chat_repository import ChatRepository
from app.db.repositories.document_repository import DocumentRepository
from app.db.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.db.repositories.tenant_repository import TenantRepository
from app.db.repositories.user_repository import UserRepository
from app.libs.vector_db_connection import probe_vector_store_async
from app.modules.config_center.application.services import ConfigQueryService
from app.modules.ingestion.application.document_index_service import DocumentIndexService

router = APIRouter(tags=["knowledge-bases"])


def get_chat_repository(session: AsyncSession = Depends(get_session)) -> ChatRepository:
    return ChatRepository(session)


async def _vector_store_status_for_kb(
    tenant_id: str,
    kb_id: str,
    config_query: ConfigQueryService,
) -> str:
    try:
        pipeline = await config_query.get_pipeline_config(tenant_id, kb_id)
        params = dict(pipeline.indexing.parameters)
        provider = str(pipeline.indexing.provider or "pgvector").lower()
        ok = await probe_vector_store_async(params, provider=provider)
        return "online" if ok else "offline"
    except Exception:
        return "offline"


@router.get("/tenants/{tenant_id}/knowledge-bases", response_model=list[KnowledgeBaseOut])
async def list_knowledge_bases(
    tenant_id: str,
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    config_query: ConfigQueryService = Depends(get_config_query_service),
) -> list[KnowledgeBaseOut]:
    if await tenant_repo.get(tenant_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="租户不存在")
    rows = await kb_repo.list_by_tenant(tenant_id)
    if not rows:
        return []
    statuses = await asyncio.gather(
        *[_vector_store_status_for_kb(tenant_id, r.id, config_query) for r in rows]
    )
    out: list[KnowledgeBaseOut] = []
    for row, st in zip(rows, statuses, strict=True):
        base = KnowledgeBaseOut.model_validate(row)
        out.append(base.model_copy(update={"vector_store_status": st}))
    return out


@router.post(
    "/tenants/{tenant_id}/knowledge-bases",
    response_model=KnowledgeBaseOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_knowledge_base(
    tenant_id: str,
    body: KnowledgeBaseCreate,
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    config_query: ConfigQueryService = Depends(get_config_query_service),
) -> KnowledgeBaseOut:
    if await tenant_repo.get(tenant_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="租户不存在")
    row = await kb_repo.create(
        tenant_id=tenant_id,
        name=body.name,
        description=body.description,
        status=body.status,
    )
    st = await _vector_store_status_for_kb(tenant_id, row.id, config_query)
    base = KnowledgeBaseOut.model_validate(row)
    return base.model_copy(update={"vector_store_status": st})


@router.get("/knowledge-bases/{kb_id}", response_model=KnowledgeBaseOut)
async def get_knowledge_base(
    kb_id: str,
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    config_query: ConfigQueryService = Depends(get_config_query_service),
) -> KnowledgeBaseOut:
    row = await kb_repo.get(kb_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="知识库不存在")
    st = await _vector_store_status_for_kb(row.tenant_id, row.id, config_query)
    base = KnowledgeBaseOut.model_validate(row)
    return base.model_copy(update={"vector_store_status": st})


@router.delete(
    "/tenants/{tenant_id}/knowledge-bases/{kb_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_knowledge_base(
    tenant_id: str,
    kb_id: str,
    tenant_repo: TenantRepository = Depends(get_tenant_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    doc_repo: DocumentRepository = Depends(get_document_repository),
    index_service: DocumentIndexService = Depends(get_document_index_service),
    user_repo: UserRepository = Depends(get_user_repository),
    chat_repo: ChatRepository = Depends(get_chat_repository),
) -> None:
    if await tenant_repo.get(tenant_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="租户不存在")
    kb = await kb_repo.get(kb_id)
    if kb is None or kb.tenant_id != tenant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="知识库不存在")

    other_ids = [r.id for r in await kb_repo.list_by_tenant(tenant_id) if r.id != kb_id]
    replacement = other_ids[0] if other_ids else None

    for doc in await doc_repo.list_by_kb(tenant_id=tenant_id, kb_id=kb_id):
        await index_service.purge_document_vectors(doc.id)

    await kb_repo.session.execute(delete(RetrievalLog).where(RetrievalLog.kb_id == kb_id))
    await kb_repo.session.execute(delete(ConfigInstance).where(ConfigInstance.kb_id == kb_id))

    for user in await user_repo.list_all():
        raw = user.rag_default_kb_ids_json
        if not raw:
            continue
        try:
            arr = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if not isinstance(arr, list) or kb_id not in arr:
            continue
        new_arr = [str(x) for x in arr if str(x) != kb_id]
        await user_repo.update_rag_defaults(
            user.id,
            rag_default_kb_ids_json=json.dumps(new_arr, ensure_ascii=False) if new_arr else None,
        )

    for conv in await chat_repo.list_conversations_for_tenant(tenant_id):
        ids: list[str]
        if conv.kb_ids_json:
            try:
                parsed = json.loads(conv.kb_ids_json)
                ids = [str(x) for x in parsed] if isinstance(parsed, list) else [str(conv.kb_id)]
            except (json.JSONDecodeError, TypeError):
                ids = [str(conv.kb_id)]
        else:
            ids = [str(conv.kb_id)]
        if kb_id not in ids:
            continue
        new_ids = [x for x in ids if x != kb_id]
        if new_ids:
            conv.kb_id = new_ids[0]
            conv.kb_ids_json = json.dumps(new_ids, ensure_ascii=False)
            await chat_repo.session.flush()
        elif replacement:
            conv.kb_id = replacement
            conv.kb_ids_json = json.dumps([replacement], ensure_ascii=False)
            await chat_repo.session.flush()
        else:
            await chat_repo.delete_conversation_by_id(conv.id)

    ok = await kb_repo.delete_by_id_for_tenant(kb_id, tenant_id)
    if not ok:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="知识库不存在")
