"""检索候选按逻辑 chunk 合并（多向量 / 多子查询）。"""

from __future__ import annotations

from app.libs.doc_models import RetrievalCandidate


def logical_chunk_key(c: RetrievalCandidate) -> str:
    """向量行可能带 ::mv: 后缀；metadata / attributes 中的 logical_chunk_id 优先。"""
    m = c.metadata.get("logical_chunk_id")
    if not isinstance(m, str) or not m.strip():
        attr = c.metadata.get("attributes")
        if isinstance(attr, dict):
            inner = attr.get("logical_chunk_id")
            if isinstance(inner, str) and inner.strip():
                m = inner
    if isinstance(m, str) and m.strip():
        return m.strip()
    cid = c.chunk_id
    if "::mv:" in cid:
        return cid.split("::mv:", 1)[0]
    return cid


def merge_by_logical_chunk_max_score(candidates: list[RetrievalCandidate]) -> list[RetrievalCandidate]:
    """同一逻辑块多条命中时保留 score 最高的一条。"""
    best: dict[str, RetrievalCandidate] = {}
    for c in candidates:
        k = logical_chunk_key(c)
        prev = best.get(k)
        if prev is None or c.score > prev.score:
            best[k] = c
    return sorted(best.values(), key=lambda x: -x.score)


def chunk_table_lookup_id(c: RetrievalCandidate) -> str:
    """chunk 表主键为逻辑块 id（无 ::mv: 后缀）。"""
    return logical_chunk_key(c)
