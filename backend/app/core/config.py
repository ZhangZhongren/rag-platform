from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


ROOT_DIR = Path(__file__).resolve().parents[3]
DEFAULT_CONFIG_MD = ROOT_DIR / "config.md"
DOTENV_PATH = ROOT_DIR / ".env"


def _load_dotenv_if_present() -> None:
    """若存在项目根目录 `.env` 则加载到进程环境；不覆盖已在环境中设置的变量。
    无 `.env` 时依赖系统/容器注入的环境变量。"""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    if DOTENV_PATH.is_file():
        load_dotenv(DOTENV_PATH, override=False)


def _load_markdown_key_values(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}

    values: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("##"):
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    return values


def _read_value(raw: dict[str, str], key: str, default: Any) -> Any:
    return os.getenv(key.upper(), raw.get(key, default))


def _clean_bootstrap_str(value: str | None) -> str | None:
    """去掉 .env / 复制粘贴带来的首尾空白与 CRLF，避免与输入密码不一致。"""
    if value is None:
        return None
    s = str(value).strip().replace("\r", "").replace("\n", "")
    return s or None


class PostgresSettings(BaseModel):
    host: str = "localhost"
    port: int = 5432
    user: str = "postgres"
    password: str = "postgres"
    database: str = "postgres"
    db_schema: str = "rag"

    @property
    def async_dsn(self) -> str:
        return (
            f"postgresql+asyncpg://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.database}"
        )

    @property
    def sync_dsn(self) -> str:
        return (
            f"postgresql+psycopg://{self.user}:{self.password}"
            f"@{self.host}:{self.port}/{self.database}"
        )


class RedisSettings(BaseModel):
    host: str = "localhost"
    port: int = 6379
    db: int = 0

    @property
    def dsn(self) -> str:
        return f"redis://{self.host}:{self.port}/{self.db}"


class CelerySettings(BaseModel):
    task_default_queue: str = "rag-default"
    task_ingestion_queue: str = "rag-ingestion"
    result_expires_seconds: int = 3600
    task_always_eager: bool = False


class LoggingSettings(BaseModel):
    level: str = "INFO"
    json_logs: bool = False


class ModelSettings(BaseModel):
    root_dir: Path


class OpenAISettings(BaseModel):
    api_key: str | None = None
    base_url: str | None = None
    """检索改写/压缩等使用的默认补全模型（OpenAI 兼容 API）。"""
    default_chat_model: str = "gpt-4o-mini"


class OcrSettings(BaseModel):
    """独立 PaddleOCR 服务根 URL（如 http://127.0.0.1:8890）。未配置时知识查询图片仍走 Docling。"""

    service_url: str | None = None


class AuthSettings(BaseModel):
    """JWT 与可选的首个管理员账号（库中无任何用户时自动创建）。"""

    jwt_secret: str = "dev-change-me"
    jwt_expire_minutes: int = 60 * 24 * 7
    bootstrap_username: str | None = None
    bootstrap_password: str | None = None
    bootstrap_sync_password: bool = Field(
        default=False,
        description="为 True 时，若已存在同名用户，启动时用 .env 中的密码覆盖其哈希",
    )


class AppSettings(BaseModel):
    app_name: str = "rag-platform-backend"
    app_env: str = "dev"
    api_prefix: str = "/api/v1"
    config_md_path: Path = DEFAULT_CONFIG_MD
    """上传文件落盘目录（multipart 入库前暂存）。"""
    upload_dir: Path
    postgres: PostgresSettings
    redis: RedisSettings = Field(default_factory=RedisSettings)
    celery: CelerySettings = Field(default_factory=CelerySettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    models: ModelSettings
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    ocr: OcrSettings = Field(default_factory=OcrSettings)


@lru_cache(maxsize=1)
def get_settings() -> AppSettings:
    _load_dotenv_if_present()
    raw = _load_markdown_key_values(DEFAULT_CONFIG_MD)
    # 数据库连接仅从环境变量 / .env 读取（POSTGRES_*），不再从 config.md 读取。
    postgres = PostgresSettings(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "law"),
        password=os.getenv("POSTGRES_PASSWORD", "law_agent_secure_password"),
        database=os.getenv("POSTGRES_DB", "law_kb"),
        db_schema=os.getenv("POSTGRES_SCHEMA", "rag"),
    )
    redis = RedisSettings(
        host=_read_value(raw, "redis_host", "localhost"),
        port=int(_read_value(raw, "redis_port", 6379)),
        db=int(_read_value(raw, "redis_db", 0)),
    )
    app_env = os.getenv("APP_ENV", "dev")
    celery_eager_env = os.getenv("CELERY_TASK_ALWAYS_EAGER")
    # 未显式设置时：非 production 默认同步执行入库任务，避免本地未起 Redis/Celery 时 upload 直接 500
    if celery_eager_env is None:
        celery_task_always_eager = app_env.lower() != "production"
    else:
        celery_task_always_eager = celery_eager_env.lower() == "true"
    return AppSettings(
        app_name=os.getenv("APP_NAME", "rag-platform-backend"),
        app_env=app_env,
        api_prefix=os.getenv("API_PREFIX", "/api/v1"),
        config_md_path=DEFAULT_CONFIG_MD,
        upload_dir=Path(os.getenv("UPLOAD_DIR", str(ROOT_DIR / "data" / "uploads"))).resolve(),
        postgres=postgres,
        redis=redis,
        celery=CelerySettings(
            task_default_queue=os.getenv("CELERY_TASK_DEFAULT_QUEUE", "rag-default"),
            task_ingestion_queue=os.getenv("CELERY_TASK_INGESTION_QUEUE", "rag-ingestion"),
            result_expires_seconds=int(os.getenv("CELERY_RESULT_EXPIRES_SECONDS", "3600")),
            task_always_eager=celery_task_always_eager,
        ),
        logging=LoggingSettings(
            level=os.getenv("LOG_LEVEL", "INFO"),
            json_logs=os.getenv("LOG_JSON", "false").lower() == "true",
        ),
        models=ModelSettings(
            root_dir=Path(
                os.getenv(
                    "LOCAL_EMBEDDING_MODEL_ROOT",
                    str(ROOT_DIR / "backend" / "models"),
                )
            )
        ),
        openai=OpenAISettings(
            api_key=os.getenv("OPENAI_API_KEY"),
            base_url=os.getenv("OPENAI_BASE_URL"),
            default_chat_model=os.getenv("OPENAI_DEFAULT_MODEL", "gpt-4o-mini"),
        ),
        auth=AuthSettings(
            jwt_secret=os.getenv("JWT_SECRET", raw.get("jwt_secret", "dev-change-me")),
            jwt_expire_minutes=int(os.getenv("JWT_EXPIRE_MINUTES", raw.get("jwt_expire_minutes", str(60 * 24 * 7)))),
            bootstrap_username=_clean_bootstrap_str(
                os.getenv("AUTH_BOOTSTRAP_USERNAME") or raw.get("auth_bootstrap_username")
            ),
            bootstrap_password=_clean_bootstrap_str(
                os.getenv("AUTH_BOOTSTRAP_PASSWORD") or raw.get("auth_bootstrap_password")
            ),
            bootstrap_sync_password=os.getenv("AUTH_BOOTSTRAP_SYNC_PASSWORD", "").lower()
            in ("1", "true", "yes"),
        ),
        ocr=OcrSettings(
            service_url=_clean_bootstrap_str(os.getenv("OCR_SERVICE_URL") or raw.get("ocr_service_url")),
        ),
    )
