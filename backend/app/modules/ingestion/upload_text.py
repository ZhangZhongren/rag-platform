"""上传入库：标题清洗、HTML 内容嗅探（用于自动走 Docling 转换）。"""

from __future__ import annotations

import mimetypes
from pathlib import Path


_MAX_TITLE_STEM = 200
_INVALID_FILENAME_CHARS = frozenset('\\/:*?"<>|\n\r\t')


def sanitize_document_title_stem(title: str) -> str:
    t = "".join("_" if c in _INVALID_FILENAME_CHARS else c for c in (title or "").strip())
    t = t.strip(" .")
    return (t[:_MAX_TITLE_STEM] if t else "document")


def looks_like_html(text: str) -> bool:
    """粗略判断是否为 HTML 文档（粘贴或 .txt 误存时使用）。"""
    if not text or not text.strip():
        return False
    s = text.strip()
    head = s[:12000].lower()
    if head.startswith("<!doctype html") or head.startswith("<html"):
        return True
    if not s.startswith("<"):
        return False
    fr = s[:8000].lower()
    return "<body" in fr or "<head" in fr or ("<div" in fr and "</div>" in s.lower())


def _guess_mime(suffix: str) -> str:
    g, _ = mimetypes.guess_type(f"x{suffix}")
    return g or "application/octet-stream"


def effective_suffix_and_mime_from_bytes(*, filename: str | None, content: bytes) -> tuple[str, str]:
    """
    根据原始文件名与内容决定存储扩展名与 MIME。
    对疑似文本类扩展名会嗅探 UTF-8 内容；若为 HTML 则改为 .html 以便 Docling 解析。
    """
    raw = filename or "upload.bin"
    suffix = Path(raw).suffix.lower()
    if not suffix:
        suffix = ".bin"
    if not suffix.startswith("."):
        suffix = "." + suffix
    sniff_exts = {".txt", ".text", ".log", ".bin"}
    if suffix in sniff_exts:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            return suffix, _guess_mime(suffix)
        if looks_like_html(text):
            return ".html", "text/html"
        if suffix == ".bin" and text.strip():
            return ".txt", "text/plain"
        return suffix, "text/plain" if suffix in {".txt", ".text", ".log"} else _guess_mime(suffix)

    if suffix in (".html", ".htm"):
        return suffix, "text/html"
    if suffix == ".md":
        return suffix, "text/markdown"
    return suffix[:32], _guess_mime(suffix)


def suffix_and_mime_from_pasted_text(text: str) -> tuple[str, str]:
    """粘贴正文：HTML 则存为 .html（Docling），否则 .txt。"""
    if looks_like_html(text):
        return ".html", "text/html"
    return ".txt", "text/plain"
