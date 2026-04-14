from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


ModuleName = Literal["parser", "chunking", "embedding", "indexing", "retrieval", "rerank"]
MODULE_NAMES: tuple[ModuleName, ...] = (
    "parser",
    "chunking",
    "embedding",
    "indexing",
    "retrieval",
    "rerank",
)


class ModuleConfig(BaseModel):
    provider: str
    enabled: bool = True
    version: str = "v1"
    parameters: dict[str, Any] = Field(default_factory=dict)


class PipelineConfig(BaseModel):
    parser: ModuleConfig
    chunking: ModuleConfig
    embedding: ModuleConfig
    indexing: ModuleConfig
    retrieval: ModuleConfig
    rerank: ModuleConfig

    @classmethod
    def default(cls) -> "PipelineConfig":
        return cls(
            parser=ModuleConfig(
                provider="docling",
                parameters={
                    "extract_tables": True,
                    "extract_images": False,
                    "max_num_pages": 2000,
                    "max_file_size": 104857600,
                },
            ),
            chunking=ModuleConfig(
                provider="length",
                parameters={
                    "chunk_size": 800,
                    "chunk_overlap": 120,
                },
            ),
            embedding=ModuleConfig(
                provider="bge",
                parameters={
                    "model_name": "bge-base-zh-v1.5",
                    "model_path": "backend/models/bge-base-zh-v1.5",
                    "device": "auto",
                    "batch_size": 16,
                    "max_length": 512,
                    "normalize": True,
                    "query_instruction": "为这个句子生成表示以用于检索相关文章：",
                    "passage_instruction": "",
                },
            ),
            indexing=ModuleConfig(
                provider="pgvector",
                parameters={
                    "table_name_template": "kb_{tenant_id}_{kb_id}_embeddings",
                    "metric_type": "COSINE",
                    "ann_index_enabled": False,
                    "pgvector_host": "",
                    "pgvector_port": 5432,
                    "pgvector_user": "",
                    "pgvector_password": "",
                    "pgvector_database": "",
                    "pgvector_schema": "",
                    "multi_vector_enabled": False,
                },
            ),
            retrieval=ModuleConfig(
                provider="vector",
                parameters={
                    "top_k": 5,
                    "score_threshold": 0.0,
                    "query_rewriter": "noop",
                    "multi_query_per_top_k": 12,
                    "llm_rewrite_max_queries": 4,
                    "llm_rewrite_min_chars": 80,
                    "context_compressor": "noop",
                    "compress_max_chunks": 8,
                },
            ),
            rerank=ModuleConfig(
                provider="noop",
                enabled=False,
                parameters={},
            ),
        )


class ConfigSchemaDefinition(BaseModel):
    module: ModuleName
    provider: str
    version: str = "v1"
    definition: dict[str, Any]
