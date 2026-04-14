"""使用 Docling DocumentConverter 从本地文件提取文本（图片 OCR / 版式文档等）。"""

from __future__ import annotations

import asyncio
import mimetypes
from functools import lru_cache
from pathlib import Path

from docling.document_converter import DocumentConverter, ImageFormatOption
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import EasyOcrOptions, PdfPipelineOptions

# 知识查询「上传图片」允许的扩展名（含部分剪贴板/移动端格式）
IMAGE_SUFFIXES: frozenset[str] = frozenset(
    {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff", ".heic", ".heif"}
)

MAX_IMAGE_BYTES: int = 15 * 1024 * 1024


@lru_cache(maxsize=1)
def _get_image_ocr_converter() -> DocumentConverter:
    """
    图片专用：必须开启 OCR。默认 DocumentConverter 对纯位图可能不走 OCR，导致导出文本为空。
    """
    pipeline_options = PdfPipelineOptions(
        do_ocr=True,
        ocr_options=EasyOcrOptions(
            lang=["ch_sim", "en"],
            download_enabled=True,
        ),
    )
    return DocumentConverter(
        format_options={
            InputFormat.IMAGE: ImageFormatOption(pipeline_options=pipeline_options),
        }
    )


def sniff_image_suffix(head: bytes) -> str:
    """根据文件头判断图片类型（剪贴板 blob 常无扩展名）。"""
    if len(head) < 12:
        return ""
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if head[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    if head[:2] == b"BM":
        return ".bmp"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tiff"
    # HEIC/HEIF: ftyp 位于 offset 4
    if len(head) >= 12 and head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"hevc", b"heim", b"heis", b"mif1", b"msf1"):
            return ".heic"
    return ""


def resolve_image_suffix(filename: str | None, content_type: str | None, head: bytes) -> str:
    """优先文件名/MIME，否则魔数。"""
    s = guess_suffix_from_upload(filename, content_type)
    if s:
        return s
    return sniff_image_suffix(head[:64])


def extract_text_from_path_sync(path: Path, *, max_file_size: int = MAX_IMAGE_BYTES) -> str:
    """同步：Docling 转文本；失败抛 ValueError 或底层异常。"""
    st = path.stat()
    if st.st_size > max_file_size:
        raise ValueError(f"文件超过 {max_file_size // (1024 * 1024)}MB 限制")
    if st.st_size == 0:
        raise ValueError("空文件")

    converter = _get_image_ocr_converter()
    result = converter.convert(
        path,
        raises_on_error=True,
        max_num_pages=2**31 - 1,
        max_file_size=max_file_size,
    )
    if not hasattr(result, "document") or result.document is None:
        raise ValueError("Docling 未返回文档内容")

    text = result.document.export_to_text()
    if not text.strip():
        text = result.document.export_to_markdown()
    if not text.strip():
        raise ValueError(
            "未能从图片中识别出文字（若为首用 OCR，请等待模型下载完成后再试；或图片中确实无文字）"
        )
    return text.strip()


async def extract_text_from_path(path: Path, *, max_file_size: int = MAX_IMAGE_BYTES) -> str:
    return await asyncio.to_thread(extract_text_from_path_sync, path, max_file_size=max_file_size)


def guess_suffix_from_upload(filename: str | None, content_type: str | None) -> str:
    fn = (filename or "").strip()
    suf = Path(fn).suffix.lower()
    if suf in IMAGE_SUFFIXES:
        return suf
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct in ("image/jpeg", "image/jpg", "image/pjpeg"):
        return ".jpg"
    if ct == "image/png":
        return ".png"
    if ct == "image/webp":
        return ".webp"
    if ct == "image/gif":
        return ".gif"
    if ct in ("image/bmp", "image/x-ms-bmp"):
        return ".bmp"
    if ct in ("image/tiff", "image/tif"):
        return ".tiff"
    if ct in ("image/heic", "image/heif"):
        return ".heic"
    if ct == "application/octet-stream":
        return ""
    ext = mimetypes.guess_extension(ct or "")
    if ext and ext.lower() in IMAGE_SUFFIXES:
        return ext.lower()
    return ""
