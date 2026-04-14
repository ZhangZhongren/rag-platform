"""调用独立 PaddleOCR HTTP 服务。"""

from __future__ import annotations

import httpx


def _error_detail(response: httpx.Response) -> str:
    try:
        j = response.json()
        d = j.get("detail")
        if isinstance(d, list):
            return "; ".join(str(x) for x in d)
        if d is not None:
            return str(d)
        return str(j)
    except Exception:
        return response.text or response.reason_phrase


async def extract_text_via_paddle_ocr_service(
    base_url: str,
    *,
    raw: bytes,
    filename: str,
    content_type: str | None,
) -> str:
    """POST multipart 到 {base}/v1/ocr，返回识别文本。"""
    url = base_url.rstrip("/") + "/v1/ocr"
    ct = (content_type or "").split(";")[0].strip() or "application/octet-stream"
    timeout = httpx.Timeout(300.0, connect=30.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            files = {"file": (filename, raw, ct)}
            r = await client.post(url, files=files)
        except httpx.RequestError as e:
            raise RuntimeError(f"无法连接 OCR 服务：{e}") from e

    if r.status_code == 400:
        raise ValueError(_error_detail(r))
    if r.status_code == 503:
        raise RuntimeError(f"OCR 引擎未就绪：{_error_detail(r)}")
    if r.status_code >= 500:
        raise RuntimeError(f"OCR 服务错误 {r.status_code}：{_error_detail(r)}")
    r.raise_for_status()
    data = r.json()
    text = (data.get("text") or "").strip()
    if not text:
        raise ValueError("OCR 返回空文本")
    return text
