"""Excel 批量导入知识：模版生成与行解析。"""

from __future__ import annotations

from io import BytesIO
from typing import Final

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font

from app.modules.ingestion.upload_text import sanitize_document_title_stem, suffix_and_mime_from_pasted_text

MAX_EXCEL_ROWS: Final[int] = 1000
MAX_TITLE_LEN: Final[int] = 255

# 表头（首行）可识别的列名
_TITLE_ALIASES: Final[frozenset[str]] = frozenset({"标题", "title", "名称", "name"})
_BODY_ALIASES: Final[frozenset[str]] = frozenset({"正文", "content", "内容", "body", "文本", "text"})


def build_excel_template_bytes() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "知识条目"
    ws["A1"] = "标题"
    ws["B1"] = "正文"
    for c in ("A1", "B1"):
        ws[c].font = Font(bold=True)
    ws["A2"] = "示例：产品退货政策"
    ws["B2"] = "在此填写纯文本或 HTML；HTML 将经 Docling 解析。"
    ws.column_dimensions["A"].width = 28
    ws.column_dimensions["B"].width = 64
    ws.freeze_panes = "A2"
    bio = BytesIO()
    wb.save(bio)
    return bio.getvalue()


def _find_col(headers: list[str], aliases: frozenset[str]) -> int | None:
    for i, raw in enumerate(headers):
        h = (raw or "").strip()
        if not h:
            continue
        if h in aliases:
            return i
        low = h.lower()
        if low in {a.lower() for a in aliases}:
            return i
    return None


def parse_excel_knowledge_rows(data: bytes) -> tuple[list[tuple[int, str, str]], int]:
    """
    解析 Excel：首行为表头，需含「标题」「正文」列（或英文别名）。
    返回 ([(sheet_row_number, title, body), ...], skipped_empty_count)
    """
    bio = BytesIO(data)
    wb = load_workbook(bio, read_only=True, data_only=True)
    try:
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header_row = next(rows_iter)
        except StopIteration:
            raise ValueError("Excel 为空") from None
        headers = [("" if c is None else str(c)).strip() for c in header_row]
        ti = _find_col(headers, _TITLE_ALIASES)
        bi = _find_col(headers, _BODY_ALIASES)
        if ti is None or bi is None:
            raise ValueError("首行需包含「标题」与「正文」两列（也支持 title/content 等英文表头）")

        out: list[tuple[int, str, str]] = []
        skipped = 0
        sheet_row = 1
        for row in rows_iter:
            sheet_row += 1
            if len(out) >= MAX_EXCEL_ROWS:
                raise ValueError(f"单次最多导入 {MAX_EXCEL_ROWS} 条，请分批上传")
            cells = list(row)
            def cell(idx: int) -> str:
                if idx >= len(cells) or cells[idx] is None:
                    return ""
                return str(cells[idx]).strip()

            title = cell(ti)
            body = cell(bi)
            if not title and not body:
                skipped += 1
                continue
            if not title or not body:
                skipped += 1
                continue
            if len(title) > MAX_TITLE_LEN:
                title = title[:MAX_TITLE_LEN]
            out.append((sheet_row, title, body))
        if not out:
            raise ValueError("没有有效数据行（需同时填写标题与正文）")
        return out, skipped
    finally:
        wb.close()


def row_to_temp_file_params(title: str, body: str) -> tuple[str, str, str]:
    """
    返回 (display_filename, suffix, mime) 用于写入临时文件。
    display_filename 不含路径；suffix 含点号。
    """
    stem = sanitize_document_title_stem(title)
    suffix, mime = suffix_and_mime_from_pasted_text(body)
    return f"{stem}{suffix}", suffix, mime
