from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import (
    get_current_user,
    get_knowledge_base_repository,
    get_rag_model_preset_repository,
    get_rag_system_prompt_repository,
    get_session,
    get_user_repository,
)
from app.api.schemas.rag_profile import (
    ModelPresetCreate,
    ModelPresetOut,
    ModelPresetPatch,
    ModelPresetReorderBody,
    RagProfileOut,
    RagProfilePatch,
    SystemPromptCreate,
    SystemPromptOut,
    SystemPromptPatch,
    SystemPromptReorderBody,
)
from app.db.models.rag_model_preset import RagModelPreset
from app.db.models.rag_system_prompt import RagSystemPrompt
from app.db.models.user import User
from app.db.repositories.knowledge_base_repository import KnowledgeBaseRepository
from app.db.repositories.rag_model_preset_repository import RagModelPresetRepository
from app.db.repositories.rag_system_prompt_repository import RagSystemPromptRepository
from app.db.repositories.user_repository import UserRepository

router = APIRouter(tags=["chat"])


def _dedupe(ids: list[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for x in ids:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _prompt_to_out(row: RagSystemPrompt) -> SystemPromptOut:
    return SystemPromptOut(
        id=row.id,
        name=row.name,
        sort_order=row.sort_order,
        prompt_rag=row.prompt_rag,
        prompt_no_kb=row.prompt_no_kb,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _preset_to_out(row: RagModelPreset) -> ModelPresetOut:
    return ModelPresetOut(
        id=row.id,
        name=row.name,
        sort_order=row.sort_order,
        provider=row.provider,  # type: ignore[arg-type]
        base_url=row.base_url,
        model=row.model,
        max_tokens=row.max_tokens,
        temperature=row.temperature,
        top_p=row.top_p,
        api_key_set=bool(row.api_key and str(row.api_key).strip()),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


async def _build_rag_profile(
    user_id: str,
    user_repo: UserRepository,
    preset_repo: RagModelPresetRepository,
    prompt_repo: RagSystemPromptRepository,
) -> RagProfileOut:
    u = await user_repo.get_by_id(user_id)
    if u is None:
        raise HTTPException(status_code=401, detail="用户不存在")
    presets = await preset_repo.list_for_user(user_id)
    prompts = await prompt_repo.list_for_user(user_id)
    kb_ids: list[str] = []
    if u.rag_default_kb_ids_json:
        try:
            raw = json.loads(u.rag_default_kb_ids_json)
            if isinstance(raw, list):
                kb_ids = [str(x) for x in raw]
        except json.JSONDecodeError:
            kb_ids = []
    return RagProfileOut(
        model_presets=[_preset_to_out(p) for p in presets],
        system_prompts=[_prompt_to_out(p) for p in prompts],
        default_kb_ids=kb_ids,
        default_model_preset_id=u.rag_default_model_preset_id,
        default_system_prompt_id=u.rag_default_system_prompt_id,
    )


@router.get("/chat/rag-profile", response_model=RagProfileOut)
async def get_rag_profile(
    current: User = Depends(get_current_user),
    user_repo: UserRepository = Depends(get_user_repository),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
) -> RagProfileOut:
    return await _build_rag_profile(current.id, user_repo, preset_repo, prompt_repo)


@router.patch("/chat/rag-profile", response_model=RagProfileOut)
async def patch_rag_profile(
    body: RagProfilePatch,
    current: User = Depends(get_current_user),
    user_repo: UserRepository = Depends(get_user_repository),
    kb_repo: KnowledgeBaseRepository = Depends(get_knowledge_base_repository),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
) -> RagProfileOut:
    patch = body.model_dump(exclude_unset=True)
    values: dict[str, object] = {}

    if "default_kb_ids" in patch:
        ids = _dedupe(patch["default_kb_ids"] or [])
        for kid in ids:
            kb = await kb_repo.get(kid)
            if kb is None:
                raise HTTPException(status_code=404, detail=f"知识库不存在: {kid}")
        values["rag_default_kb_ids_json"] = json.dumps(ids, ensure_ascii=False) if ids else None

    if "default_model_preset_id" in patch:
        pid = patch["default_model_preset_id"]
        if pid is None:
            values["rag_default_model_preset_id"] = None
        else:
            p = await preset_repo.get_for_user(str(pid), current.id)
            if p is None:
                raise HTTPException(status_code=404, detail="模型预设不存在")
            values["rag_default_model_preset_id"] = p.id

    if "default_system_prompt_id" in patch:
        sid = patch["default_system_prompt_id"]
        if sid is None:
            values["rag_default_system_prompt_id"] = None
        else:
            sp = await prompt_repo.get_for_user(str(sid), current.id)
            if sp is None:
                raise HTTPException(status_code=404, detail="系统提示词预设不存在")
            values["rag_default_system_prompt_id"] = sp.id

    if values:
        await user_repo.update_rag_profile_fields(current.id, values)

    return await _build_rag_profile(current.id, user_repo, preset_repo, prompt_repo)


@router.post("/chat/model-presets", response_model=ModelPresetOut, status_code=status.HTTP_201_CREATED)
async def create_model_preset(
    body: ModelPresetCreate,
    current: User = Depends(get_current_user),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
) -> ModelPresetOut:
    row = await preset_repo.create(
        user_id=current.id,
        name=body.name.strip(),
        provider=body.provider,
        base_url=body.base_url.strip() if body.base_url else None,
        api_key=body.api_key.strip() if body.api_key else None,
        model=body.model.strip(),
        max_tokens=body.max_tokens,
        temperature=body.temperature,
        top_p=body.top_p,
    )
    return _preset_to_out(row)


@router.patch("/chat/model-presets/{preset_id}", response_model=ModelPresetOut)
async def patch_model_preset(
    preset_id: str,
    body: ModelPresetPatch,
    current: User = Depends(get_current_user),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
) -> ModelPresetOut:
    p = body.model_dump(exclude_unset=True)
    clear_key = "api_key" in p and (p["api_key"] is None or p["api_key"] == "")
    api_key_val = p.get("api_key")
    api_key_set = isinstance(api_key_val, str) and bool(api_key_val.strip())
    row = await preset_repo.update(
        preset_id,
        current.id,
        name=p.get("name"),
        provider=p.get("provider"),
        base_url=p.get("base_url"),
        api_key=api_key_val.strip() if api_key_set else None,
        clear_api_key=clear_key,
        model=p.get("model"),
        max_tokens=p.get("max_tokens"),
        temperature=p.get("temperature"),
        top_p=p.get("top_p"),
    )
    if row is None:
        raise HTTPException(status_code=404, detail="预设不存在")
    return _preset_to_out(row)


@router.delete("/chat/model-presets/{preset_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model_preset(
    preset_id: str,
    current: User = Depends(get_current_user),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
) -> None:
    ok = await preset_repo.delete(preset_id, current.id)
    if not ok:
        raise HTTPException(status_code=404, detail="预设不存在")


@router.put("/chat/model-presets/reorder", response_model=list[ModelPresetOut])
async def reorder_model_presets(
    body: ModelPresetReorderBody,
    current: User = Depends(get_current_user),
    preset_repo: RagModelPresetRepository = Depends(get_rag_model_preset_repository),
) -> list[ModelPresetOut]:
    existing = {p.id for p in await preset_repo.list_for_user(current.id)}
    if set(body.ordered_ids) != existing or len(body.ordered_ids) != len(existing):
        raise HTTPException(status_code=400, detail="ordered_ids 必须包含当前用户全部预设且顺序完整")
    await preset_repo.reorder(current.id, body.ordered_ids)
    rows = await preset_repo.list_for_user(current.id)
    return [_preset_to_out(p) for p in rows]


@router.post("/chat/system-prompts", response_model=SystemPromptOut, status_code=status.HTTP_201_CREATED)
async def create_system_prompt(
    body: SystemPromptCreate,
    current: User = Depends(get_current_user),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
) -> SystemPromptOut:
    pr = body.prompt_rag.strip()
    pnk = body.prompt_no_kb.strip() if body.prompt_no_kb else None
    row = await prompt_repo.create(
        user_id=current.id,
        name=body.name.strip(),
        prompt_rag=pr,
        prompt_no_kb=pnk or None,
    )
    return _prompt_to_out(row)


@router.patch("/chat/system-prompts/{prompt_id}", response_model=SystemPromptOut)
async def patch_system_prompt(
    prompt_id: str,
    body: SystemPromptPatch,
    current: User = Depends(get_current_user),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
) -> SystemPromptOut:
    p = body.model_dump(exclude_unset=True)
    clear_no_kb = "prompt_no_kb" in p and (p["prompt_no_kb"] is None or p["prompt_no_kb"] == "")
    pnk_val = p.get("prompt_no_kb")
    pnk_set = isinstance(pnk_val, str) and bool(pnk_val.strip())
    name_v = p.get("name")
    pr_v = p.get("prompt_rag")
    row = await prompt_repo.update(
        prompt_id,
        current.id,
        name=name_v.strip() if isinstance(name_v, str) else None,
        prompt_rag=pr_v.strip() if isinstance(pr_v, str) else None,
        prompt_no_kb=pnk_val.strip() if pnk_set else None,
        clear_prompt_no_kb=clear_no_kb,
    )
    if row is None:
        raise HTTPException(status_code=404, detail="预设不存在")
    return _prompt_to_out(row)


@router.delete("/chat/system-prompts/{prompt_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_system_prompt(
    prompt_id: str,
    current: User = Depends(get_current_user),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
) -> None:
    ok = await prompt_repo.delete(prompt_id, current.id)
    if not ok:
        raise HTTPException(status_code=404, detail="预设不存在")


@router.put("/chat/system-prompts/reorder", response_model=list[SystemPromptOut])
async def reorder_system_prompts(
    body: SystemPromptReorderBody,
    current: User = Depends(get_current_user),
    prompt_repo: RagSystemPromptRepository = Depends(get_rag_system_prompt_repository),
) -> list[SystemPromptOut]:
    existing = {p.id for p in await prompt_repo.list_for_user(current.id)}
    if set(body.ordered_ids) != existing or len(body.ordered_ids) != len(existing):
        raise HTTPException(status_code=400, detail="ordered_ids 必须包含当前用户全部预设且顺序完整")
    await prompt_repo.reorder(current.id, body.ordered_ids)
    rows = await prompt_repo.list_for_user(current.id)
    return [_prompt_to_out(p) for p in rows]
