from celery import Celery

from app.core.config import get_settings


settings = get_settings()

celery_app = Celery(
    settings.app_name,
    broker=settings.redis.dsn,
    backend=settings.redis.dsn,
)
celery_app.conf.task_default_queue = settings.celery.task_default_queue
celery_app.conf.result_expires = settings.celery.result_expires_seconds
celery_app.conf.task_always_eager = settings.celery.task_always_eager
