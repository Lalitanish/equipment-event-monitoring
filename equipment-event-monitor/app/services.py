import csv, io
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from .database import SessionLocal
from .models import Task, EventCodeRule, ProcessedEvent, Execution
from .simulator import MACHINES

def as_utc(dt):
    if dt.tzinfo is None: return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)

def task_dict(t):
    return {"task_id": t.id, "machine_id": t.machine_id, "start_at": as_utc(t.start_at),
            "stop_at": as_utc(t.stop_at), "interval_minutes": t.interval_minutes,
            "last_processed_cursor": t.last_processed_cursor, "status": t.status}

def is_due(task, now):
    now = as_utc(now); start = as_utc(task.start_at); stop = as_utc(task.stop_at)
    if task.status != "ACTIVE" or now < start or now >= stop: return False
    # First run at start_at; subsequent slots are anchored to start_at.
    return int((now - start).total_seconds()) % (task.interval_minutes * 60) < 5

def process_task(task_id: int, simulator_url: str):
    import httpx
    db = SessionLocal()
    execution = None
    try:
        task = db.get(Task, task_id)
        if task is None or task.status != "ACTIVE": return
        now = datetime.now(timezone.utc)
        if now < as_utc(task.start_at) or now >= as_utc(task.stop_at): return
        execution = Execution(task_id=task.id, status="RUNNING")
        db.add(execution); db.commit(); db.refresh(execution)
        try:
            with httpx.Client(timeout=10) as client:
                response = client.post(f"{simulator_url}/v1/simulator/download",
                    json={"machine_id": task.machine_id, "last_processed_cursor": task.last_processed_cursor})
                if response.status_code == 204:
                    execution.status = "SKIPPED"; execution.finished_at = datetime.now(timezone.utc)
                    db.commit(); return
                response.raise_for_status()
                meta = response.json()
                file_response = client.get(f"{simulator_url}{meta['download_url']}")
                file_response.raise_for_status()
            rows = list(csv.DictReader(io.StringIO(file_response.text)))
            if not rows or len(rows) > 500: raise ValueError("CSV must contain between 1 and 500 rows")
            parsed = []
            previous = task.last_processed_cursor
            for row in rows:
                cursor = int(row["cursor"])
                stamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if cursor <= previous: raise ValueError("CSV cursors are not strictly increasing")
                previous = cursor
                parsed.append((cursor, as_utc(stamp), row["event_code"].strip().upper()))
            if parsed[0][0] != meta["start_cursor"] or parsed[-1][0] != meta["end_cursor"]:
                raise ValueError("Snapshot metadata does not match CSV rows")
            rules = {r.event_code: r.severity for r in db.scalars(select(EventCodeRule).where(EventCodeRule.active.is_(True))).all()}
            # Event inserts and cursor advancement are atomic. Unique key makes redelivery idempotent.
            for cursor, stamp, code in parsed:
                severity = rules.get(code)
                if severity:
                    exists = db.scalar(select(ProcessedEvent.id).where(
                        ProcessedEvent.machine_id == task.machine_id, ProcessedEvent.cursor == cursor))
                    if not exists:
                        db.add(ProcessedEvent(machine_id=task.machine_id, cursor=cursor,
                                              timestamp=stamp, event_code=code, severity=severity))
                        execution.matching_events_stored += 1
            task.last_processed_cursor = meta["end_cursor"]
            execution.file_name = meta["file_name"]
            execution.start_cursor = meta["start_cursor"]; execution.end_cursor = meta["end_cursor"]
            execution.records_downloaded = len(parsed)
            execution.status = "SUCCESS"; execution.finished_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as exc:
            db.rollback()
            # Preserve an execution row even when the processing transaction fails.
            execution = db.get(Execution, execution.id) if execution else None
            if execution:
                execution.status = "FAILED"; execution.error_message = str(exc)[:2000]
                execution.finished_at = datetime.now(timezone.utc); db.commit()
    finally:
        db.close()
