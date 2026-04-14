from __future__ import annotations

from typing import Any

from app.db.models.rag_model_preset import RagModelPreset
from app.modules.chat.llm_config import LlmRuntimeConfig


def rag_preset_to_llm_dict(p: RagModelPreset) -> dict[str, Any]:
    return LlmRuntimeConfig.model_validate(
        {
            "provider": p.provider,
            "base_url": p.base_url,
            "api_key": p.api_key,
            "model": p.model,
            "max_tokens": p.max_tokens,
            "temperature": p.temperature,
            "top_p": p.top_p,
        }
    ).model_dump()
