from __future__ import annotations

from typing import Any

from openai import AsyncOpenAI

from app.core.config import get_settings
from app.core.exceptions import ConfigurationError
from app.libs.doc_models import EmbeddingBatch
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter


class OpenAIEmbeddingAdapter(EmbeddingAdapter):
    async def embed(
        self,
        texts: list[str],
        config: dict[str, Any],
        task_type: str = "passage",
    ) -> EmbeddingBatch:
        settings = get_settings()
        api_key = str(config.get("api_key") or settings.openai.api_key or "").strip()
        if not api_key:
            raise ConfigurationError(
                "OpenAI embedding provider requires OPENAI_API_KEY "
                "or embedding.parameters.api_key."
            )

        model = str(config.get("model", "text-embedding-3-small"))
        dimensions = config.get("dimensions")
        client = AsyncOpenAI(
            api_key=api_key,
            base_url=str(config.get("base_url") or settings.openai.base_url or "").strip() or None,
        )
        request_kwargs: dict[str, Any] = {
            "model": model,
            "input": texts,
        }
        if dimensions:
            request_kwargs["dimensions"] = int(dimensions)
        response = await client.embeddings.create(**request_kwargs)
        vectors = [item.embedding for item in response.data]
        return EmbeddingBatch(
            provider="openai",
            model=model,
            dimension=len(vectors[0]) if vectors else int(dimensions or 0),
            vectors=vectors,
        )
