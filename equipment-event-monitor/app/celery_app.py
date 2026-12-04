from celery import Celery
from .config import settings

celery_app = Celery(
    "equipment_monitor",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.worker"],
)

celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    beat_schedule={
        "dispatch-due-tasks": {
            "task": "app.worker.dispatch_due_tasks",
            "schedule": settings.beat_poll_seconds,
        }
    },
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)
