from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from app.libs.doc_models import ChunkDocument, RetrievalCandidate
from app.modules.ingestion.interfaces.vector_store import (
    DeleteResult,
    IndexHandle,
    UpsertResult,
    VectorStoreAdapter,
)


def _collection_name(config: dict[str, Any]) -> str:
    template = str(
        config.get("collection_name_template") or config.get("table_name_template") or "kb_{tenant_id}_{kb_id}_vectors"
    )
    raw = template.format(
        tenant_id=str(config.get("tenant_id", "unknown")),
        kb_id=str(config.get("kb_id", "unknown")),
    )
    sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", raw).lower()
    if sanitized and sanitized[0].isdigit():
        sanitized = f"kb_{sanitized}"
    return sanitized[:255]


def _conn_params(config: dict[str, Any]) -> dict[str, Any]:
    host = str(config.get("milvus_host") or "").strip() or "127.0.0.1"
    try:
        port = int(config.get("milvus_port") or 19530)
    except (TypeError, ValueError):
        port = 19530
    user = str(config.get("milvus_user") or "").strip()
    password = str(config.get("milvus_password") or "")
    db = str(config.get("milvus_database") or "default").strip() or "default"
    out: dict[str, Any] = {"host": host, "port": str(port)}
    if user:
        out["user"] = user
    if password:
        out["password"] = password
    if db and db != "default":
        out["db_name"] = db
    return out


def _alias(config: dict[str, Any]) -> str:
    p = _conn_params(config)
    raw = f"{p.get('host')}:{p.get('port')}:{p.get('user', '')}:{p.get('db_name', 'default')}"
    h = hex(abs(hash(raw)) % (16**12))[2:].zfill(12)
    return f"milvus_{h}"


def _metric_pair(index_config: dict[str, Any]) -> tuple[str, str]:
    raw = str(index_config.get("metric_type") or "COSINE").upper()
    if raw in ("COSINE", "IP", "L2"):
        return raw, raw
    return "COSINE", "COSINE"


def _sync_connect(alias: str, config: dict[str, Any]) -> None:
    from pymilvus import connections  # type: ignore[import-not-found]

    params = _conn_params(config)
    try:
        if connections.has_connection(alias):
            connections.disconnect(alias)
    except Exception:
        pass
    kwargs: dict[str, Any] = {"alias": alias, "host": params["host"], "port": params["port"]}
    if "user" in params:
        kwargs["user"] = params["user"]
    if "password" in params:
        kwargs["password"] = params["password"]
    if "db_name" in params:
        kwargs["db_name"] = params["db_name"]
    connections.connect(**kwargs)


def _sync_disconnect(alias: str) -> None:
    from pymilvus import connections  # type: ignore[import-not-found]

    try:
        connections.disconnect(alias)
    except Exception:
        pass


_RAG_MILVUS_FIELD_NAMES = frozenset(
    {"chunk_id", "document_id", "ordinal", "content", "metadata", "embedding"}
)


def _verify_existing_rag_schema(
    alias: str,
    name: str,
    *,
    expected_dim: int | None,
) -> None:
    """已存在的集合必须与平台内置 RAG Schema 一致；否则写入/检索会在错误字段上操作或静默失败。"""
    from pymilvus import Collection, DataType, utility  # type: ignore[import-not-found]

    if not utility.has_collection(name, using=alias):
        return
    col = Collection(name, using=alias)
    by_name = {f.name: f for f in col.schema.fields}
    missing = sorted(_RAG_MILVUS_FIELD_NAMES - set(by_name.keys()))
    if missing:
        raise ValueError(
            f"Milvus 集合「{name}」已存在，但字段与本平台 RAG 约定不一致（缺少: {', '.join(missing)}）。"
            "旧业务集合常用 id、vector、title 等字段；本平台固定使用 chunk_id、embedding、metadata 等。"
            "请勿复用旧 Collection：请在索引配置里改用新的 collection_name_template，或删除该集合后重新同步向量。"
        )
    emb = by_name.get("embedding")
    if emb is None or emb.dtype != DataType.FLOAT_VECTOR:
        raise ValueError(
            f"Milvus 集合「{name}」中向量字段必须名为 embedding 且类型为 FLOAT_VECTOR，与当前 Schema 不符。"
        )
    edim = emb.params.get("dim") if getattr(emb, "params", None) else None
    if expected_dim is not None and edim is not None and int(edim) != int(expected_dim):
        raise ValueError(
            f"Milvus 集合「{name}」中 embedding 维度为 {edim}，与当前嵌入模型输出维度 {expected_dim} 不一致。"
            "请使用新集合名或调整嵌入模型与建表时维度一致。"
        )


def _ensure_collection_with_cfg(alias: str, name: str, dimension: int, metric: str, cfg: dict[str, Any]) -> None:
    from pymilvus import (  # type: ignore[import-not-found]
        Collection,
        CollectionSchema,
        DataType,
        FieldSchema,
        utility,
    )

    if utility.has_collection(name, using=alias):
        _verify_existing_rag_schema(alias, name, expected_dim=dimension)
        return
    fields = [
        FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=64, is_primary=True, auto_id=False),
        FieldSchema(name="document_id", dtype=DataType.VARCHAR, max_length=64),
        FieldSchema(name="ordinal", dtype=DataType.INT64),
        FieldSchema(name="content", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="metadata", dtype=DataType.VARCHAR, max_length=65535),
        FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=dimension),
    ]
    schema = CollectionSchema(fields=fields, description="rag kb embeddings")
    collection = Collection(name=name, schema=schema, using=alias)
    idx_type = str(cfg.get("index_type") or "IVF_FLAT").upper()
    try:
        nlist = int(cfg.get("milvus_nlist") or 1024)
    except (TypeError, ValueError):
        nlist = 1024
    if idx_type in ("AUTOINDEX", "AUTO"):
        index_params = {"metric_type": metric, "index_type": "AUTOINDEX"}
    elif idx_type == "HNSW":
        index_params = {"metric_type": metric, "index_type": "HNSW", "params": {"M": 16, "efConstruction": 256}}
    else:
        index_params = {"metric_type": metric, "index_type": "IVF_FLAT", "params": {"nlist": nlist}}
    collection.create_index(field_name="embedding", index_params=index_params)
    collection.load()


def _hit_field(hit: Any, name: str) -> Any:
    fd = getattr(hit, "fields", None)
    if isinstance(fd, dict) and name in fd:
        return fd.get(name)
    ent = getattr(hit, "entity", None)
    if isinstance(ent, dict):
        return ent.get(name)
    if ent is not None:
        v = getattr(ent, name, None)
        if v is not None:
            return v
    return None


def _metadata_matches(meta: dict[str, Any], filters: dict[str, Any]) -> bool:
    if not filters:
        return True
    for k, v in filters.items():
        if meta.get(k) != v:
            return False
    return True


class MilvusAdapter(VectorStoreAdapter):
    """Milvus 向量存储；使用 pymilvus 同步客户端，经 asyncio.to_thread 包装。"""

    async def create_index(self, index_config: dict[str, Any]) -> IndexHandle:
        dim = int(index_config["dimension"])
        metric, _ = _metric_pair(index_config)
        name = _collection_name(index_config)
        alias = _alias(index_config)

        def _run() -> None:
            _sync_connect(alias, index_config)
            try:
                _ensure_collection_with_cfg(alias, name, dim, metric, dict(index_config))
            finally:
                _sync_disconnect(alias)

        await asyncio.to_thread(_run)
        return IndexHandle(index_name=name, backend="milvus", metadata={"dimension": dim, "metric": metric})

    async def upsert(
        self,
        chunks: list[ChunkDocument],
        vectors: list[list[float]],
        index_config: dict[str, Any],
    ) -> UpsertResult:
        if not chunks:
            return UpsertResult(index_name=_collection_name(index_config), row_count=0, metadata={})

        metric, _ = _metric_pair(index_config)
        name = _collection_name(index_config)
        alias = _alias(index_config)
        dim = len(vectors[0])

        def _run() -> None:
            from pymilvus import Collection  # type: ignore[import-not-found]

            _sync_connect(alias, index_config)
            try:
                _ensure_collection_with_cfg(alias, name, dim, metric, dict(index_config))
                col = Collection(name, using=alias)
                col.load()
                ids = [c.chunk_id for c in chunks]
                if ids:
                    quoted = ", ".join(json.dumps(x) for x in ids)
                    col.delete(expr=f"chunk_id in [{quoted}]")
                chunk_ids: list[str] = []
                doc_ids: list[str] = []
                ordinals: list[int] = []
                contents: list[str] = []
                metas: list[str] = []
                embs: list[list[float]] = []
                for ch, vec in zip(chunks, vectors, strict=True):
                    meta_s = json.dumps(ch.metadata.model_dump(), ensure_ascii=False)
                    if len(ch.text) > 65000:
                        text = ch.text[:65000] + "…"
                    else:
                        text = ch.text
                    if len(meta_s) > 65000:
                        meta_s = meta_s[:65000] + "…"
                    chunk_ids.append(ch.chunk_id)
                    doc_ids.append(ch.document_id)
                    ordinals.append(int(ch.ordinal))
                    contents.append(text)
                    metas.append(meta_s)
                    embs.append(vec)
                col.insert([chunk_ids, doc_ids, ordinals, contents, metas, embs])
                col.flush()
            finally:
                _sync_disconnect(alias)

        await asyncio.to_thread(_run)
        return UpsertResult(index_name=name, row_count=len(chunks), metadata={})

    async def search(
        self,
        query_vector: list[float],
        search_config: dict[str, Any],
    ) -> list[RetrievalCandidate]:
        name = _collection_name(search_config)
        alias = _alias(search_config)
        metric, _ = _metric_pair(search_config)
        top_k = int(search_config.get("top_k", 5))
        filters = search_config.get("filters") or {}
        if not isinstance(filters, dict):
            filters = {}
        try:
            nprobe = int(search_config.get("milvus_nprobe") or 16)
        except (TypeError, ValueError):
            nprobe = 16
        try:
            ef = int(search_config.get("milvus_ef") or 64)
        except (TypeError, ValueError):
            ef = 64
        idx_type = str(search_config.get("index_type") or "IVF_FLAT").upper()

        def _run() -> list[RetrievalCandidate]:
            from pymilvus import Collection, utility  # type: ignore[import-not-found]

            _sync_connect(alias, search_config)
            try:
                if not utility.has_collection(name, using=alias):
                    return []
                _verify_existing_rag_schema(
                    alias,
                    name,
                    expected_dim=len(query_vector) if query_vector else None,
                )
                col = Collection(name, using=alias)
                col.load()
                if idx_type == "HNSW":
                    search_params = {"metric_type": metric, "params": {"ef": ef}}
                elif idx_type in ("AUTOINDEX", "AUTO"):
                    search_params = {"metric_type": metric, "params": {}}
                else:
                    search_params = {"metric_type": metric, "params": {"nprobe": nprobe}}
                res = col.search(
                    data=[query_vector],
                    anns_field="embedding",
                    param=search_params,
                    limit=top_k * 3 if filters else top_k,
                    output_fields=["chunk_id", "document_id", "content", "metadata", "ordinal"],
                )
                out: list[RetrievalCandidate] = []
                for hits in res:
                    for hit in hits:
                        dist = float(hit.distance)
                        score = max(0.0, min(1.0, 1.0 - dist))
                        chunk_id = _hit_field(hit, "chunk_id")
                        document_id = _hit_field(hit, "document_id")
                        content = _hit_field(hit, "content") or ""
                        meta_raw = _hit_field(hit, "metadata") or "{}"
                        try:
                            meta_dict = json.loads(meta_raw) if isinstance(meta_raw, str) else dict(meta_raw or {})
                        except (json.JSONDecodeError, TypeError):
                            meta_dict = {}
                        if filters and not _metadata_matches(meta_dict, filters):
                            continue
                        out.append(
                            RetrievalCandidate(
                                chunk_id=str(chunk_id),
                                document_id=str(document_id),
                                text=str(content),
                                score=score,
                                metadata=meta_dict,
                            )
                        )
                        if len(out) >= top_k:
                            break
                    break
                return out[:top_k]
            finally:
                _sync_disconnect(alias)

        return await asyncio.to_thread(_run)

    async def delete(
        self,
        filter_expression: dict[str, Any],
        index_config: dict[str, Any],
    ) -> DeleteResult:
        name = _collection_name(index_config)
        alias = _alias(index_config)

        def _run() -> int:
            from pymilvus import Collection, utility  # type: ignore[import-not-found]

            _sync_connect(alias, index_config)
            try:
                if not utility.has_collection(name, using=alias):
                    return 0
                _verify_existing_rag_schema(alias, name, expected_dim=None)
                col = Collection(name, using=alias)
                col.load()
                if set(filter_expression.keys()) == {"document_id"}:
                    did = str(filter_expression["document_id"])
                    expr = f"document_id == {json.dumps(did)}"
                else:
                    return 0
                r = col.delete(expr)
                col.flush()
                dc = getattr(r, "delete_count", None)
                if dc is not None:
                    return int(dc)
                pr = getattr(r, "primary_keys", None)
                return len(pr) if pr is not None else 0
            finally:
                _sync_disconnect(alias)

        deleted = await asyncio.to_thread(_run)
        return DeleteResult(deleted_count=deleted, metadata={})
