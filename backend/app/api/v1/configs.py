from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_config_admin_service, get_config_query_service
from app.api.schemas.config_instances import (
    ConfigInstanceOut,
    ConfigInstancePatchBody,
    ConfigInstanceUpsertBody,
    PipelineValidateBody,
    PipelineValidateResponse,
)
from app.modules.config_center.application.config_admin_service import ConfigAdminService
from app.modules.config_center.application.services import ConfigQueryService

router = APIRouter(tags=["configs"])


@router.get("/configs/ping")
async def configs_ping() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/configs/pipeline/{tenant_id}/{kb_id}")
async def get_pipeline_config(
    tenant_id: str,
    kb_id: str,
    service: ConfigQueryService = Depends(get_config_query_service),
) -> dict:
    try:
        config = await service.get_pipeline_config(tenant_id=tenant_id, kb_id=kb_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return config.model_dump()


@router.get("/configs/instances", response_model=list[ConfigInstanceOut])
async def list_config_instances(
    tenant_id: Annotated[str, Query(min_length=1)],
    kb_id: str | None = None,
    active_only: bool = False,
    service: ConfigAdminService = Depends(get_config_admin_service),
) -> list[ConfigInstanceOut]:
    rows = await service.list_instances(
        tenant_id=tenant_id,
        kb_id=kb_id,
        active_only=active_only,
    )
    return [ConfigInstanceOut.model_validate(r) for r in rows]


@router.get("/configs/instances/{config_id}", response_model=ConfigInstanceOut)
async def get_config_instance(
    config_id: str,
    service: ConfigAdminService = Depends(get_config_admin_service),
) -> ConfigInstanceOut:
    row = await service.get_instance(config_id)
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="config_instance 不存在")
    return ConfigInstanceOut.model_validate(row)


@router.post("/configs/instances", response_model=ConfigInstanceOut, status_code=status.HTTP_201_CREATED)
async def upsert_config_instance(
    body: ConfigInstanceUpsertBody,
    service: ConfigAdminService = Depends(get_config_admin_service),
) -> ConfigInstanceOut:
    try:
        row = await service.upsert_instance(
            tenant_id=body.tenant_id,
            kb_id=body.kb_id,
            module=body.module,
            provider=body.provider,
            version=body.version,
            payload=body.payload,
            is_active=body.is_active,
            validate_effective=body.validate_effective,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return ConfigInstanceOut.model_validate(row)


@router.patch("/configs/instances/{config_id}", response_model=ConfigInstanceOut)
async def patch_config_instance(
    config_id: str,
    body: ConfigInstancePatchBody,
    service: ConfigAdminService = Depends(get_config_admin_service),
) -> ConfigInstanceOut:
    try:
        row = await service.patch_instance(
            config_id,
            payload=body.payload,
            is_active=body.is_active,
            validate_effective=body.validate_effective,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="config_instance 不存在")
    return ConfigInstanceOut.model_validate(row)


@router.post("/configs/pipeline/validate", response_model=PipelineValidateResponse)
async def validate_pipeline_config(
    body: PipelineValidateBody,
    service: ConfigAdminService = Depends(get_config_admin_service),
) -> PipelineValidateResponse:
    try:
        pipeline = await service.validate_pipeline_for_scope(
            tenant_id=body.tenant_id,
            kb_id=body.kb_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return PipelineValidateResponse(ok=True, pipeline=pipeline.model_dump())
