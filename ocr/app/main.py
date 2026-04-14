"""独立 OCR 服务：PaddleOCR，供主后端通过 HTTP 调用。"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any

import cv2
import numpy as np
from fastapi import FastAPI, File, HTTPException, UploadFile
from numpy.typing import NDArray
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# 启动时初始化，避免每次请求加载模型
_ocr_engine: Any = None


def _decode_image(data: bytes) -> NDArray[np.uint8]:
    if not data:
        raise ValueError("空文件")
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("无法解码为图片（格式不支持或数据损坏）")
    return img


def _ocr_result_to_text(result: Any) -> str:
    """解析 PaddleOCR 2.x 返回结构：list[页面] -> 每行 [box, (text, score)]。"""
    if not result:
        return ""
    lines: list[str] = []
    for page in result:
        if not page:
            continue
        for item in page:
            if not item or len(item) < 2:
                continue
            text_info = item[1]
            if isinstance(text_info, (list, tuple)) and len(text_info) >= 1:
                lines.append(str(text_info[0]))
            elif isinstance(text_info, str):
                lines.append(text_info)
    return "\n".join(lines).strip()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _ocr_engine
    lang = os.getenv("PADDLE_OCR_LANG", "ch")
    # 容器内默认 CPU；有 NVIDIA 时可设 PADDLE_OCR_USE_GPU=true
    use_gpu = os.getenv("PADDLE_OCR_USE_GPU", "false").lower() in ("1", "true", "yes")
    logger.info("loading PaddleOCR lang=%s use_gpu=%s", lang, use_gpu)
    try:
        from paddleocr import PaddleOCR

        _ocr_engine = PaddleOCR(
            use_angle_cls=True,
            lang=lang,
            use_gpu=use_gpu,
            show_log=False,
        )
    except Exception:
        logger.exception("PaddleOCR init failed")
        raise
    logger.info("PaddleOCR ready")
    yield
    _ocr_engine = None


app = FastAPI(title="rag-platform-ocr", version="0.1.0", lifespan=lifespan)


class OcrOut(BaseModel):
    text: str


class HealthOut(BaseModel):
    status: str
    engine: str


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok" if _ocr_engine is not None else "starting", engine="paddleocr")


@app.post("/v1/ocr", response_model=OcrOut)
async def run_ocr(file: UploadFile = File(...)) -> OcrOut:
    if _ocr_engine is None:
        raise HTTPException(status_code=503, detail="OCR 引擎未就绪")
    raw = await file.read()
    try:
        img = _decode_image(raw)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    try:
        # PaddleOCR 同步推理，在线程池执行避免阻塞事件循环
        import asyncio

        result = await asyncio.to_thread(_ocr_engine.ocr, img, cls=True)
    except Exception as e:
        logger.exception("paddle ocr failed")
        raise HTTPException(status_code=500, detail=f"OCR 执行失败：{e}") from e

    text = _ocr_result_to_text(result)
    if not text:
        raise HTTPException(
            status_code=400,
            detail="未识别到文字（图片中可能无文本或质量过低）",
        )
    return OcrOut(text=text)
