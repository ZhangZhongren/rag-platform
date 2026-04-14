"""将异常映射为稳定类别，便于日志、告警与任务错误字段。"""

from __future__ import annotations

from app.core.exceptions import AdapterExecutionError, AppError, ConfigurationError, NotFoundError


def classify_exception(exc: BaseException) -> str:
    if isinstance(exc, AdapterExecutionError):
        return "adapter_execution"
    if isinstance(exc, ConfigurationError):
        return "configuration"
    if isinstance(exc, NotFoundError):
        return "not_found"
    if isinstance(exc, AppError):
        return "app_error"
    return type(exc).__name__


def format_task_error_message(exc: BaseException, *, max_len: int = 1000) -> str:
    """生成写入 ingestion_task.error_message 的文本，带 [类别] 前缀。"""
    kind = classify_exception(exc)
    body = f"{kind}: {exc}"
    if len(body) <= max_len:
        return body
    return body[: max_len - 3] + "..."
