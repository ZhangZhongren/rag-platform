from __future__ import annotations

import asyncio
from functools import lru_cache
from pathlib import Path
from typing import Any

import torch
import torch.nn.functional as F
from transformers import AutoModel, AutoTokenizer

from app.core.config import ROOT_DIR, get_settings
from app.core.exceptions import ConfigurationError
from app.libs.doc_models import EmbeddingBatch
from app.modules.ingestion.interfaces.embedder import EmbeddingAdapter


class BGEEmbeddingAdapter(EmbeddingAdapter):
    async def embed(
        self,
        texts: list[str],
        config: dict[str, Any],
        task_type: str = "passage",
    ) -> EmbeddingBatch:
        if not texts:
            return EmbeddingBatch(
                provider="bge",
                model=str(config.get("model_name", "bge-base-zh-v1.5")),
                dimension=int(config.get("dimension", 768)),
                vectors=[],
            )

        resolved = self._resolve_runtime_config(config)
        embeddings = await asyncio.to_thread(self._embed_sync, texts, resolved, task_type)
        return EmbeddingBatch(
            provider="bge",
            model=resolved["model_name"],
            dimension=len(embeddings[0]),
            vectors=embeddings,
        )

    def _embed_sync(
        self,
        texts: list[str],
        config: dict[str, Any],
        task_type: str,
    ) -> list[list[float]]:
        model_path = str(config["model_path"])
        device = str(config["device"])
        batch_size = int(config["batch_size"])
        max_length = int(config["max_length"])
        normalize = bool(config["normalize"])
        model_name = str(config["model_name"])

        tokenizer, model = self._load_model(model_path, device)
        prepared_texts = self._prepare_texts(texts, config, task_type)
        vectors: list[list[float]] = []

        for start in range(0, len(prepared_texts), batch_size):
            batch_texts = prepared_texts[start : start + batch_size]
            encoded = tokenizer(
                batch_texts,
                padding=True,
                truncation=True,
                max_length=max_length,
                return_tensors="pt",
            )
            encoded = {key: value.to(device) for key, value in encoded.items()}
            with torch.no_grad():
                outputs = model(**encoded)
                cls_embeddings = outputs.last_hidden_state[:, 0]
                if normalize:
                    cls_embeddings = F.normalize(cls_embeddings, p=2, dim=1)
            vectors.extend(cls_embeddings.cpu().tolist())

        if not vectors:
            raise ConfigurationError(f"No embeddings generated for model '{model_name}'")
        return vectors

    def _prepare_texts(
        self,
        texts: list[str],
        config: dict[str, Any],
        task_type: str,
    ) -> list[str]:
        if task_type == "query":
            instruction = str(config.get("query_instruction", "")).strip()
        else:
            instruction = str(config.get("passage_instruction", "")).strip()

        if not instruction:
            return texts
        return [f"{instruction}{text}" for text in texts]

    def _resolve_runtime_config(self, config: dict[str, Any]) -> dict[str, Any]:
        settings = get_settings()
        model_name = str(config.get("model_name", "bge-base-zh-v1.5"))
        model_path = self._resolve_model_path(config.get("model_path"), model_name)
        if not model_path.exists():
            raise ConfigurationError(
                f"BGE model path does not exist: {model_path}. "
                f"Please place the local model under '{settings.models.root_dir / model_name}' "
                "or override embedding.parameters.model_path."
            )

        return {
            "model_name": model_name,
            "model_path": str(model_path),
            "device": self._resolve_device(str(config.get("device", "auto"))),
            "batch_size": int(config.get("batch_size", 16)),
            "max_length": int(config.get("max_length", 512)),
            "normalize": bool(config.get("normalize", True)),
            "query_instruction": config.get(
                "query_instruction",
                "为这个句子生成表示以用于检索相关文章：",
            ),
            "passage_instruction": config.get("passage_instruction", ""),
        }

    def _resolve_model_path(self, configured_path: Any, model_name: str) -> Path:
        settings = get_settings()
        if configured_path:
            path = Path(str(configured_path))
            if not path.is_absolute():
                path = ROOT_DIR / path
            return path.resolve()
        return (settings.models.root_dir / model_name).resolve()

    def _resolve_device(self, configured_device: str) -> str:
        device = configured_device.lower()
        if device != "auto":
            return device
        if torch.cuda.is_available():
            return "cuda"
        if hasattr(torch.backends, "mps") and torch.backends.mps.is_available():
            return "mps"
        return "cpu"

    @staticmethod
    @lru_cache(maxsize=4)
    def _load_model(model_path: str, device: str):
        tokenizer = AutoTokenizer.from_pretrained(model_path)
        model = AutoModel.from_pretrained(model_path)
        model.to(device)
        model.eval()
        return tokenizer, model

