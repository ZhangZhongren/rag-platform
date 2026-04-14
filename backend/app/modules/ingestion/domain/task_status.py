"""ingestion_task.status 取值（细分流水线阶段）。"""

from __future__ import annotations


class IngestionTaskStatus:
    PENDING = "PENDING"
    RUNNING_RESOLVE = "RUNNING_RESOLVE"
    RUNNING_PARSE = "RUNNING_PARSE"
    RUNNING_CHUNK = "RUNNING_CHUNK"
    RUNNING_EMBED = "RUNNING_EMBED"
    RUNNING_INDEX = "RUNNING_INDEX"
    SUCCESS = "SUCCESS"
    FAILED = "FAILED"
