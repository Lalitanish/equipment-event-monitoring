from datetime import datetime, timezone
from sqlalchemy import select
from .celery_app import celery_app
from .database import SessionLocal
from .models import Task
from .services import is_due, process_task
from .config import settings

@celery_app.task(name="app.worker.dispatch_due_tasks")
def dispatch_due_tasks():
    db = SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        tasks = db.scalars(select(Task).where(Task.status == "ACTIVE", Task.deleted.is_(False))).all()
        for task in tasks:
            if now >= task.stop_at.replace(tzinfo=task.stop_at.tzinfo or timezone.utc):
                task.status = "COMPLETED"
            elif is_due(task, now):
                run_task.delay(task.id, settings.simulator_url)
        db.commit()
    finally: db.close()

@celery_app.task(name="app.worker.process_task")
def run_task(task_id: int, simulator_url: str | None = None):
    process_task(task_id, simulator_url or settings.simulator_url)
