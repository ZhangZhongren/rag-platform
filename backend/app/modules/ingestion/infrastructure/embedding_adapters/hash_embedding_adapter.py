from __future__ import annotations

import hashlib
import math
import re

from app.libs.doc_models import EmbeddingBatch
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter


class HashEmbeddingAdapter(EmbeddingAdapter):
    async def embed(
        self,
        texts: list[str],
        config: dict[str, object],
        task_type: str = "passage",
    ) -> EmbeddingBatch:
        dimension = int(config.get("dimension", 64))
        model = str(config.get("model", "local-hash-v1"))
        vectors = [self._embed(text, dimension) for text in texts]
        return EmbeddingBatch(
            provider="hash",
            model=model,
            dimension=dimension,
            vectors=vectors,
        )

    def _embed(self, text: str, dimension: int) -> list[float]:
        vector = [0.0] * dimension
        tokens = re.findall(r"\w+|[^\w\s]", text.lower())
        if not tokens:
            return vector

        for index, token in enumerate(tokens):
            digest = hashlib.sha256(f"{token}:{index}".encode("utf-8")).digest()
            bucket = int.from_bytes(digest[:4], "big") % dimension
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            weight = 1.0 + (digest[5] / 255.0)
            vector[bucket] += sign * weight

        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]
