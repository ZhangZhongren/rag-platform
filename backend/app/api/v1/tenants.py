from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_tenant_repository
from app.api.schemas.tenants import TenantCreate, TenantOut
from app.db.repositories.tenant_repository import TenantRepository

router = APIRouter(tags=["tenants"])


@router.get("/tenants", response_model=list[TenantOut])
async def list_tenants(repo: TenantRepository = Depends(get_tenant_repository)) -> list[TenantOut]:
    rows = await repo.list_all()
    return [TenantOut.model_validate(r) for r in rows]


@router.post("/tenants", response_model=TenantOut, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    body: TenantCreate,
    repo: TenantRepository = Depends(get_tenant_repository),
) -> TenantOut:
    try:
        row = await repo.create(name=body.name, status=body.status)
    except IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="租户名称已存在",
        ) from exc
    return TenantOut.model_validate(row)


@router.get("/tenants/{tenant_id}", response_model=TenantOut)
async def get_tenant(
    tenant_id: str,
    repo: TenantRepository = Depends(get_tenant_repository),
) -> TenantOut:
    row = await repo.get(tenant_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="租户不存在")
    return TenantOut.model_validate(row)
