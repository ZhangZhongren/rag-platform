from __future__ import annotations

import json
import logging
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_admin_user,
    get_chat_workflow_service,
    get_current_user,
    get_knowledge_base_repository,
    get_rag_model_preset_repository,
    get_rag_system_prompt_repository,
    get_session,
    get_user_repository,
)
from app.api.schemas.chat import (
    ConversationCreate,
    ConversationOut,
    ConversationPatch,
    FeedbackCreate,
    FeedbackOut,
    ImageExtractOut,
    LikeBody,
    LlmConfigResponse,
    LlmOptionOut,
    MessageOut,
    SendMessageBody,
    SendMessageResponse,
)
from app.db.models.chat_conversation import ChatConversation
from app.db.models.user import User
from app.db.repositories.chat_repository import ChatRepository
from app.db.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.db.repositories.rag_model_preset_repository import RagModelPresetRepository
from app.db.repositories.rag_system_prompt_repository import RagSystemPromptRepository
from app.db.repositories.user_repository import UserRepository
from app.core.config import get_settings
from app.core.exceptions import AdapterExecutionError
from app.modules.chat.application.workflow import ChatWorkflowService
from app.modules.chat.chat_history import build_chat_history_for_llm
from app.modules.chat.docling_extract import (
    IMAGE_SUFFIXES,
    MAX_IMAGE_BYTES,
    extract_text_from_path,
    resolve_image_suffix,
)
from app.modules.chat.ocr_client import extract_text_via_paddle_ocr_service
from app.modules.chat.graph import ChatFixedPlan, KbQueueItem, iterate_chat_stream
from app.modules.chat.llm_config import LlmRuntimeConfig, LlmRuntimePatch, merge_llm_model_name_sources
from app.modules.chat.preset_utils import rag_preset_to_llm_dict
from app.modules.chat.system_prompt_defaults import DEFAULT_PROMPT_NO_KB, DEFAULT_PROMPT_RAG

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])

DEFAULT_LLM_OPTIONS: list[tuple[str, str]] = [
    ("gpt-4o-mini", "GPT-4o mini"),
    ("gpt-4o", "GPT-4o"),
    ("gpt-4-turbo", "GPT-4 Turbo"),
    ("gpt-3.5-turbo", "GPT-3.5 Turbo"),
]


def get_chat_repository(session: AsyncSession = Depends(get_session)) -> ChatRepository:
    return ChatRepository(session)


async def _system_prompts_for_user(
    user_id: str,
    user_repo: UserRepository,
    prompt_repo: RagSystemPromptRepository,
) -> tuple[str, str]:
    u = await user_repo.get_by_id(user_id)
    if u is None:
        return DEFAULT_PROMPT_RAG, DEFAULT_PROMPT_NO_KB

    row = None
    if u.rag_default_system_prompt_id:
        row = await prompt_repo.get_for_user(u.rag_default_system_prompt_id, user_id)
    if row is None:
        prompts = await prompt_repo.list_for_user(user_id)
        if prompts:
            row = prompts[0]
    if row is None:
        return DEFAULT_PROMPT_RAG, DEFAULT_PROMPT_NO_KB
    pr = (row.prompt_rag or "").strip() or DEFAULT_PROMPT_RAG
    if row.prompt_no_kb is not None and row.prompt_no_kb.strip():
        pn = row.prompt_no_kb.strip()
    else:
        pn = DEFAULT_PROMPT_NO_KB
    return pr, pn


def _dedupe_kb_ids(ids: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in ids:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _row_kb_ids(conv: ChatConversation) -> list[str]:
    if conv.kb_ids_json:
        try:
            ids = json.loads(conv.kb_ids_json)
            if isinstance(ids, list) and len(ids) > 0:
                return [str(x) for x in ids]
        except json.JSONDecodeError:
            pass
    return [conv.kb_id]


def _row_llm_dict(conv: ChatConversation) -> dict[str, Any]:
    if conv.llm_config_json:
        try:
            d = json.loads(conv.llm_config_json)
            if isinstance(d, dict):
                d = dict(d)
                merged = merge_llm_model_name_sources(
                    d.get("model") if isinstance(d.get("model"), str) else None,
                    conv.llm_model,
                )
                if merged is not None:
                    d["model"] = merged
                return d
        except json.JSONDecodeError:
            pass
    return LlmRuntimeConfig(model=conv.llm_model).model_dump()


def _coerce_llm_runtime_config(conv: ChatConversation) -> LlmRuntimeConfig:
    """从会话解析 LlmRuntimeConfig；校验失败时记录日志并尽量保留 JSON/列中的 model（含 Ollama 的 :tag）。"""
    llm_d = _row_llm_dict(conv)
    try:
        return LlmRuntimeConfig.model_validate(llm_d)
    except Exception as exc:
        logger.warning(
            "llm 配置校验失败，按 model 字段降级: conv=%s err=%s",
            conv.id,
            exc,
        )
        m = None
        if isinstance(llm_d, dict) and isinstance(llm_d.get("model"), str):
            m = merge_llm_model_name_sources(llm_d["model"], conv.llm_model)
        if m is None:
            m = (conv.llm_model or "gpt-4o-mini").strip()
        return LlmRuntimeConfig(model=m)


def _to_llm_response(stored: dict[str, Any]) -> LlmConfigResponse:
    api_key_set = bool(stored.get("api_key") and str(stored["api_key"]).strip())
    pub = {k: v for k, v in stored.items() if k != "api_key"}
    c = LlmRuntimeConfig.model_validate(pub)
    return LlmConfigResponse(
        provider=c.provider,
        base_url=c.base_url,
        model=c.model,
        max_tokens=c.max_tokens,
        temperature=c.temperature,
        top_p=c.top_p,
        api_key_set=api_key_set,
    )


def conversation_to_out(conv: ChatConversation) -> ConversationOut:
    kbs = _row_kb_ids(conv)
    raw = _row_llm_dict(conv)
    llm_pub = _to_llm_response(raw)
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        tenant_id=conv.tenant_id,
        kb_ids=kbs,
        kb_id=kbs[0],
        llm_model=raw.get("model") or conv.llm_model,
        llm_config=llm_pub,
        model_preset_id=conv.model_preset_id,
        allow_llm_without_kb=bool(conv.allow_llm_without_kb),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


def _merge_llm_config(stored: dict[str, Any], patch: LlmRuntimePatch) -> dict[str, Any]:
    cur = dict(stored)
    p = patch.model_dump(exclude_unset=True)
    if "api_key" in p:
        v = p["api_key"]
        if v is None or (isinstance(v, str) and not v.strip()):
            cur.pop("api_key", None)
        else:
            cur["api_key"] = str(v).strip()
    for k in ("provider", "base_url", "model", "max_tokens", "temperature", "top_p"):
        if k not in p:
            continue
        val = p[k]
        if k == "base_url":
            cur[k] = None if val is None else (str(val).strip() or None)
        elif val is not None:
            cur[k] = val
    return cur


async def _resolve_kb_queue(
    kb_repo: KnowledgeBaseRepository,
    kb_ids: list[str],
) -> tuple[list[KbQueueItem], str, str]:
    """返回 kb_items、首库 tenant_id、首库 kb_id。"""
    items: list[KbQueueItem] = []
    first_tid: str | None = None
    first_kid: str | None = None
    for kid in kb_ids:
        kb = await kb_repo.get(kid)
        if kb is None:
            raise HTTPException(status_code=404, detail=f"知识库不存在: {kid}")
        if first_tid is None:
            first_tid, first_kid = kb.tenant_id, kb.id
        items.append(
            {
                "tenant_id": kb.tenant_id,
                "kb_id": kb.id,
                "kb_name": kb.name,
            }
        )
    assert first_tid is not None and first_kid is not None
    return items, first_tid, first_kid


def _sse_data(payload: dict[str, Any]) -> bytes:
    return ("data: " + json.dumps(payload, ensure_ascii=False, default=str) + "\n\n").encode("utf-8")


def _message_to_out(m) -> MessageOut:
    sources = None
    if m.sources_json:
        try:
            sources = json.loads(m.sources_json)
        except json.JSONDecodeError:
            sources = None
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        sources=sources if isinstance(sources, list) else None,
        liked=m.liked,
        created_at=m.created_at,
    )


@router.post("/chat/extract-image", response_model=ImageExtractOut)
async def extract_chat_image(
    file: UploadFile = File(...),
    _: User = Depends(get_current_user),
) -> ImageExtractOut:
    """上传图片识别文字：若配置 OCR_SERVICE_URL 则走 PaddleOCR 服务，否则 Docling（不落库）。"""
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="空文件")
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"图片超过 {MAX_IMAGE_BYTES // (1024 * 1024)}MB",
        )
    suf = resolve_image_suffix(file.filename, file.content_type, raw[:64])
    if not suf or suf not in IMAGE_SUFFIXES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="无法识别图片格式，请使用 png、jpg、webp、gif、bmp、tiff、heic 等常见图片",
        )
    settings = get_settings()
    if settings.ocr.service_url:
        try:
            text = await extract_text_via_paddle_ocr_service(
                settings.ocr.service_url,
                raw=raw,
                filename=file.filename or f"image{suf}",
                content_type=file.content_type,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("chat extract-image (paddle ocr) failed")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"图片解析失败：{exc}",
            ) from exc
        return ImageExtractOut(text=text)

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    dest = settings.upload_dir / f"chat-img-{uuid4().hex}{suf}"
    try:
        dest.write_bytes(raw)
        text = await extract_text_from_path(dest, max_file_size=MAX_IMAGE_BYTES)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except AdapterExecutionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("chat extract-image failed")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"图片解析失败：{exc}",
        ) from exc
    finally:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
    return ImageExtractOut(text=text)


@router.get("/chat/llm-options", response_model=list[LlmOptionOut])
async def llm_options(_: User = Depends(get_current_user)) -> list[LlmOptionOut]:
    return [LlmOptionOut(id=a, label=b) for a, b in DEFAULT_LLM_OPTIONS]


@router.get("/chat/conversations", response_model=list[ConversationOut])
async def list_conversations(
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
) -> list[ConversationOut]:
    rows = await repo.list_conversations(current.id)
    return [conversation_to_out(r) for r in rows]


@router.post("/chat/conversations", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    body: ConversationCreate,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
) -> ConversationOut:
    kb_ids = _dedupe_kb_ids(body.kb_ids)
    _, tenant_id, first_kb_id = await _resolve_kb_queue(kb_repo, kb_ids)
    mp_id: str | None = None
    if body.model_preset_id:
        preset = await preset_repo.get_for_user(body.model_preset_id, current.id)
        if preset is None:
            raise HTTPException(status_code=404, detail="模型预设不存在")
        cfg_w = rag_preset_to_llm_dict(preset)
        mp_id = preset.id
    elif body.llm_config is not None:
        cfg_w = body.llm_config.model_dump()
    else:
        cfg_w = LlmRuntimeConfig(model=body.llm_model.strip()).model_dump()
    title = (body.title or "新对话").strip() or "新对话"
    row = await repo.create_conversation(
        user_id=current.id,
        tenant_id=tenant_id,
        kb_id=first_kb_id,
        llm_model=str(cfg_w.get("model") or body.llm_model),
        kb_ids_json=json.dumps(kb_ids, ensure_ascii=False),
        llm_config_json=json.dumps(cfg_w, ensure_ascii=False),
        title=title,
        model_preset_id=mp_id,
        allow_llm_without_kb=body.allow_llm_without_kb,
    )
    return conversation_to_out(row)


@router.patch("/chat/conversations/{conversation_id}", response_model=ConversationOut)
async def patch_conversation(
    conversation_id: str,
    body: ConversationPatch,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
) -> ConversationOut:
    conv = await repo.get_conversation(conversation_id, current.id)
    if conv is None:
        raise HTTPException(status_code=404, detail="对话不存在")

    patch_dump = body.model_dump(exclude_unset=True)

    tenant_id: str | None = None
    kb_id: str | None = None
    kb_ids_json: str | None = None
    llm_model: str | None = None
    llm_config_json: str | None = None
    model_preset_id: str | None = None
    clear_model_preset_id = False
    allow_llm_without_kb: bool | None = None
    if "allow_llm_without_kb" in patch_dump:
        allow_llm_without_kb = patch_dump["allow_llm_without_kb"]

    kb_ids_in: list[str] | None = None
    if body.kb_ids is not None:
        kb_ids_in = _dedupe_kb_ids(body.kb_ids)
    elif body.kb_id is not None:
        kb_ids_in = [body.kb_id]

    if kb_ids_in is not None:
        _, tenant_id, kb_id = await _resolve_kb_queue(kb_repo, kb_ids_in)
        kb_ids_json = json.dumps(kb_ids_in, ensure_ascii=False)

    if body.model_preset_id is not None:
        preset = await preset_repo.get_for_user(body.model_preset_id, current.id)
        if preset is None:
            raise HTTPException(status_code=404, detail="模型预设不存在")
        cfg_w = rag_preset_to_llm_dict(preset)
        cfg = LlmRuntimeConfig.model_validate(cfg_w)
        llm_model = cfg.model
        llm_config_json = json.dumps(cfg.model_dump(), ensure_ascii=False)
        model_preset_id = preset.id
    elif body.clear_model_preset_link:
        clear_model_preset_id = True
    else:
        cur_llm = _row_llm_dict(conv)
        if body.llm_config is not None:
            merged = _merge_llm_config(cur_llm, body.llm_config)
            try:
                cfg = LlmRuntimeConfig.model_validate(merged)
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"LLM 配置无效: {e}") from e
            llm_model = cfg.model
            llm_config_json = json.dumps(cfg.model_dump(), ensure_ascii=False)
            clear_model_preset_id = True
        elif body.llm_model is not None:
            llm_model = body.llm_model.strip()
            cur_llm["model"] = llm_model
            cfg = LlmRuntimeConfig.model_validate(cur_llm)
            llm_config_json = json.dumps(cfg.model_dump(), ensure_ascii=False)
            clear_model_preset_id = True

    await repo.update_conversation_meta(
        conversation_id,
        current.id,
        title=body.title,
        tenant_id=tenant_id,
        kb_id=kb_id,
        llm_model=llm_model,
        kb_ids_json=kb_ids_json,
        llm_config_json=llm_config_json,
        model_preset_id=model_preset_id,
        clear_model_preset_id=clear_model_preset_id,
        allow_llm_without_kb=allow_llm_without_kb,
    )
    conv = await repo.get_conversation(conversation_id, current.id)
    assert conv is not None
    return conversation_to_out(conv)


@router.delete("/chat/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: str,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
) -> None:
    ok = await repo.delete_conversation(conversation_id, current.id)
    if not ok:
        raise HTTPException(status_code=404, detail="对话不存在")


@router.get("/chat/conversations/{conversation_id}/messages", response_model=list[MessageOut])
async def list_messages(
    conversation_id: str,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
) -> list[MessageOut]:
    conv = await repo.get_conversation(conversation_id, current.id)
    if conv is None:
        raise HTTPException(status_code=404, detail="对话不存在")
    rows = await repo.list_messages(conversation_id)
    return [_message_to_out(m) for m in rows]


@router.post("/chat/conversations/{conversation_id}/messages", response_model=SendMessageResponse)
async def send_message(
    conversation_id: str,
    body: SendMessageBody,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    user_repo: UserRepository = Depends(get_user_repository),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
    workflow: ChatWorkflowService = Depends(get_chat_workflow_service),
) -> SendMessageResponse:
    conv = await repo.get_conversation(conversation_id, current.id)
    if conv is None:
        raise HTTPException(status_code=404, detail="对话不存在")

    existing = await repo.list_messages(conversation_id)
    is_first = len([m for m in existing if m.role == "user"]) == 0

    user_msg = await repo.add_message(
        conversation_id=conversation_id,
        role="user",
        content=body.content.strip(),
    )
    if is_first and conv.title in ("新对话", ""):
        short = body.content.strip().replace("\n", " ")[:48]
        if short:
            await repo.update_conversation_meta(conversation_id, current.id, title=short + ("…" if len(body.content.strip()) > 48 else ""))

    kb_ids = _row_kb_ids(conv)
    kb_items, _, _ = await _resolve_kb_queue(kb_repo, kb_ids)
    llm_cfg = _coerce_llm_runtime_config(conv)

    pr, pn = await _system_prompts_for_user(current.id, user_repo, prompt_repo)
    rows_after = await repo.list_messages(conversation_id)
    chat_history = build_chat_history_for_llm(rows_after[:-1])
    answer, sources = await workflow.run(
        kb_items=kb_items,
        query=body.content.strip(),
        llm=llm_cfg,
        allow_llm_without_kb=bool(conv.allow_llm_without_kb),
        system_prompt_rag=pr,
        system_prompt_no_kb=pn,
        chat_history=chat_history,
    )
    assistant_msg = await repo.add_message(
        conversation_id=conversation_id,
        role="assistant",
        content=answer,
        sources=sources,
    )
    await repo.touch_conversation(conversation_id)
    return SendMessageResponse(
        user_message=_message_to_out(user_msg),
        assistant_message=_message_to_out(assistant_msg),
    )


@router.post("/chat/conversations/{conversation_id}/messages/stream")
async def send_message_stream(
    conversation_id: str,
    body: SendMessageBody,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    user_repo: UserRepository = Depends(get_user_repository),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
    workflow: ChatWorkflowService = Depends(get_chat_workflow_service),
) -> StreamingResponse:
    conv = await repo.get_conversation(conversation_id, current.id)
    if conv is None:
        raise HTTPException(status_code=404, detail="对话不存在")

    existing = await repo.list_messages(conversation_id)
    is_first = len([m for m in existing if m.role == "user"]) == 0
    content_stripped = body.content.strip()

    async def event_stream():
        try:
            user_msg = await repo.add_message(
                conversation_id=conversation_id,
                role="user",
                content=content_stripped,
            )
            if is_first and conv.title in ("新对话", ""):
                short = content_stripped.replace("\n", " ")[:48]
                if short:
                    await repo.update_conversation_meta(
                        conversation_id,
                        current.id,
                        title=short + ("…" if len(content_stripped) > 48 else ""),
                    )

            um = _message_to_out(user_msg)
            yield _sse_data({"event": "user", "user_message": um.model_dump(mode="json")})

            kb_ids = _row_kb_ids(conv)
            kb_items, _, _ = await _resolve_kb_queue(kb_repo, kb_ids)
            llm_cfg = _coerce_llm_runtime_config(conv)

            pr, pn = await _system_prompts_for_user(current.id, user_repo, prompt_repo)
            rows_after = await repo.list_messages(conversation_id)
            chat_history = build_chat_history_for_llm(rows_after[:-1])
            plan = await workflow.plan_chat(
                kb_items=kb_items,
                query=content_stripped,
                llm=llm_cfg,
                allow_llm_without_kb=bool(conv.allow_llm_without_kb),
                system_prompt_rag=pr,
                system_prompt_no_kb=pn,
                chat_history=chat_history,
            )

            if isinstance(plan, ChatFixedPlan):
                assistant_msg = await repo.add_message(
                    conversation_id=conversation_id,
                    role="assistant",
                    content=plan.answer,
                    sources=plan.sources,
                )
                await repo.touch_conversation(conversation_id)
                am = _message_to_out(assistant_msg)
                yield _sse_data({"event": "done", "assistant_message": am.model_dump(mode="json")})
                return

            parts: list[str] = []
            async for delta in iterate_chat_stream(plan):
                parts.append(delta)
                yield _sse_data({"event": "chunk", "delta": delta})
            text = "".join(parts).strip()
            assistant_msg = await repo.add_message(
                conversation_id=conversation_id,
                role="assistant",
                content=text,
                sources=plan.sources,
            )
            await repo.touch_conversation(conversation_id)
            am = _message_to_out(assistant_msg)
            yield _sse_data({"event": "done", "assistant_message": am.model_dump(mode="json")})
        except Exception as e:
            yield _sse_data({"event": "error", "detail": str(e)})
            raise

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.patch("/chat/messages/{message_id}/like", response_model=MessageOut)
async def like_message(
    message_id: str,
    body: LikeBody,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
) -> MessageOut:
    ok = await repo.set_message_liked(message_id, current.id, body.liked)
    if not ok:
        raise HTTPException(status_code=400, detail="无法更新：消息不存在或非助手消息")
    m = await repo.get_message(message_id)
    assert m is not None
    return _message_to_out(m)


@router.post("/chat/feedback", response_model=FeedbackOut, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    body: FeedbackCreate,
    current: User = Depends(get_current_user),
    repo: ChatRepository = Depends(get_chat_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
) -> FeedbackOut:
    um = await repo.get_message(body.user_message_id)
    am = await repo.get_message(body.assistant_message_id)
    if um is None or am is None or um.conversation_id != am.conversation_id:
        raise HTTPException(status_code=400, detail="消息无效")
    if um.role != "user" or am.role != "assistant":
        raise HTTPException(status_code=400, detail="消息角色不匹配")
    conv = await repo.get_conversation(um.conversation_id, current.id)
    if conv is None:
        raise HTTPException(status_code=403, detail="无权操作该对话")

    kb_ids = _row_kb_ids(conv)
    names: list[str] = []
    for kid in kb_ids:
        kb = await kb_repo.get(kid)
        names.append(kb.name if kb else kid)
    kb_name_joined = "、".join(names) if names else conv.kb_id

    row = await repo.create_feedback(
        user_id=current.id,
        conversation_id=conv.id,
        user_message_id=um.id,
        assistant_message_id=am.id,
        kb_id=conv.kb_id,
        kb_name=kb_name_joined[:255],
        question=um.content,
        answer=am.content,
        sources_json=am.sources_json,
        comment=body.comment,
    )
    return FeedbackOut(
        id=row.id,
        user_id=row.user_id,
        conversation_id=row.conversation_id,
        kb_id=row.kb_id,
        kb_name=row.kb_name,
        question=row.question,
        answer=row.answer,
        sources=json.loads(row.sources_json) if row.sources_json else None,
        comment=row.comment,
        created_at=row.created_at,
    )


@router.get("/chat/feedback", response_model=list[FeedbackOut])
async def list_feedback(
    _: User = Depends(get_admin_user),
    repo: ChatRepository = Depends(get_chat_repository),
) -> list[FeedbackOut]:
    rows = await repo.list_feedback()
    out: list[FeedbackOut] = []
    for row in rows:
        sources = None
        if row.sources_json:
            try:
                sources = json.loads(row.sources_json)
            except json.JSONDecodeError:
                sources = None
        out.append(
            FeedbackOut(
                id=row.id,
                user_id=row.user_id,
                conversation_id=row.conversation_id,
                kb_id=row.kb_id,
                kb_name=row.kb_name,
                question=row.question,
                answer=row.answer,
                sources=sources if isinstance(sources, list) else None,
                comment=row.comment,
                created_at=row.created_at,
            )
        )
    return out
