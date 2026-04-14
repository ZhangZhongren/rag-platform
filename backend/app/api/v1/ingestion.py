from __future__ import annotations

import io
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import get_ingestion_service, get_ingestion_task_repository
from app.api.schemas.ingestion_tasks import (
    ExcelImportItem,
    ExcelImportResponse,
    IngestionTaskStatusResponse,
)
from app.core.config import get_settings
from app.db.repositories.ingestion_task_repository import IngestionTaskRepository
from app.modules.ingestion.application.services import IngestionApplicationService
from app.modules.ingestion.domain.models import IngestionRequest, IngestionSubmission
from app.modules.ingestion.excel_knowledge import (
    build_excel_template_bytes,
    parse_excel_knowledge_rows,
    row_to_temp_file_params,
)
from app.modules.ingestion.upload_text import (
    effective_suffix_and_mime_from_bytes,
    sanitize_document_title_stem,
    suffix_and_mime_from_pasted_text,
)

MAX_PASTE_CHARS = 10_000_000

router = APIRouter(tags=["ingestion"])


@router.get("/ingestion/ping")
async def ingestion_ping() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ingestion/excel-template")
async def download_excel_template() -> StreamingResponse:
    """下载 Excel 批量导入模版（首行表头：标题、正文）。"""
    data = build_excel_template_bytes()
    return StreamingResponse(
        io.BytesIO(data),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="knowledge_import_template.xlsx"',
        },
    )


@router.post("/ingestion/import-excel", response_model=ExcelImportResponse)
async def import_excel_batch(
    tenant_id: str = Form(..., min_length=1),
    kb_id: str = Form(..., min_length=1),
    library_id: str | None = Form(None),
    file: UploadFile = File(...),
    service: IngestionApplicationService = Depends(get_ingestion_service),
) -> ExcelImportResponse:
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="空文件")
    fn = (file.filename or "").lower()
    if not fn.endswith(".xlsx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传 .xlsx 文件；旧版 .xls 请在 Excel 中另存为 xlsx，或先下载模版填写",
        )
    try:
        rows, skipped = parse_excel_knowledge_rows(raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    settings = get_settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    lid = library_id.strip() if library_id and library_id.strip() else None

    items: list[ExcelImportItem] = []
    for sheet_row, title, body in rows:
        display_name, suffix, mime = row_to_temp_file_params(title, body)
        dest = settings.upload_dir / f"{uuid4().hex}{suffix}"
        dest.write_text(body, encoding="utf-8")
        request = IngestionRequest(
            tenant_id=tenant_id,
            kb_id=kb_id,
            source_uri=str(dest.resolve()),
            filename=display_name,
            mime_type=mime,
            metadata={"excel_import_row": sheet_row},
            library_id=lid,
        )
        try:
            sub = await service.submit(request)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        items.append(
            ExcelImportItem(row=sheet_row, task_id=sub.task_id, document_id=sub.document_id)
        )

    return ExcelImportResponse(items=items, skipped_empty_rows=skipped)


@router.get("/ingestion/tasks/{task_id}", response_model=IngestionTaskStatusResponse)
async def get_ingestion_task(
    task_id: str,
    repo: IngestionTaskRepository = Depends(get_ingestion_task_repository),
) -> IngestionTaskStatusResponse:
    entity = await repo.get(task_id)
    if entity is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="任务不存在")
    return IngestionTaskStatusResponse.model_validate(entity)


@router.post("/ingestion/submit", response_model=IngestionSubmission)
async def submit_ingestion(
    request: IngestionRequest,
    service: IngestionApplicationService = Depends(get_ingestion_service),
) -> IngestionSubmission:
    try:
        return await service.submit(request)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/ingestion/upload", response_model=IngestionSubmission)
async def upload_and_submit(
    tenant_id: str = Form(..., min_length=1),
    kb_id: str = Form(..., min_length=1),
    library_id: str | None = Form(None),
    title: str = Form(..., min_length=1, max_length=255),
    file: Annotated[UploadFile | None, File()] = None,
    pasted_content: str | None = Form(None),
    service: IngestionApplicationService = Depends(get_ingestion_service),
) -> IngestionSubmission:
    settings = get_settings()
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    stem = sanitize_document_title_stem(title)
    lid = library_id.strip() if library_id and library_id.strip() else None

    has_file = file is not None and bool((file.filename or "").strip())
    paste = (pasted_content or "").strip() if pasted_content else ""

    if has_file:
        raw_bytes = await file.read()
        if not raw_bytes:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="空文件")
        raw_name = file.filename or "upload.bin"
        if raw_name.lower().endswith((".xlsx", ".xls")):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Excel 批量导入请切换到「Excel 批量」，或先下载模版填写后上传",
            )
        suffix, mime = effective_suffix_and_mime_from_bytes(filename=raw_name, content=raw_bytes)
        dest = settings.upload_dir / f"{uuid4().hex}{suffix}"
        dest.write_bytes(raw_bytes)
        display_name = f"{stem}{suffix}"
    elif paste:
        if len(paste) > MAX_PASTE_CHARS:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="粘贴内容过长")
        suffix, mime = suffix_and_mime_from_pasted_text(paste)
        dest = settings.upload_dir / f"{uuid4().hex}{suffix}"
        dest.write_text(paste, encoding="utf-8")
        display_name = f"{stem}{suffix}"
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="请上传文件或粘贴正文内容",
        )

    request = IngestionRequest(
        tenant_id=tenant_id,
        kb_id=kb_id,
        source_uri=str(dest.resolve()),
        filename=display_name,
        mime_type=mime,
        metadata={},
        library_id=lid,
    )
    try:
        return await service.submit(request)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
