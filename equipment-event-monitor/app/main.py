from datetime import datetime, timezone
from fastapi import FastAPI, Depends, HTTPException, Query, Response
from sqlalchemy import select, func, desc
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .models import EventCodeRule, Task, Execution, ProcessedEvent
from .schemas import RuleCreate, TaskCreate, DownloadRequest, EventsPage, EventOut
from .services import task_dict
from .simulator import router as simulator_router, generate_forever, generate_one, MACHINES
from .config import settings
import threading

app = FastAPI(title="Scheduled Equipment Event Monitoring API", version="1.0.0")
app.include_router(simulator_router)
_stop = threading.Event()
_generator = None

@app.on_event("startup")
def startup():
    global _generator
    Base.metadata.create_all(bind=engine)
    # Single Uvicorn process in Compose owns this in-memory simulator.
    if _generator is None or not _generator.is_alive():
        _stop.clear()
        _generator = threading.Thread(target=generate_forever,
            args=(_stop, settings.simulator_interval_seconds), daemon=True)
        _generator.start()

@app.on_event("shutdown")
def shutdown(): _stop.set()

@app.get("/health")
def health(): return {"status": "ok"}

@app.post("/v1/event-codes", status_code=201)
def create_rule(body: RuleCreate, db: Session = Depends(get_db)):
    existing = db.scalar(select(EventCodeRule).where(EventCodeRule.event_code == body.event_code,
                                                      EventCodeRule.active.is_(True)))
    if existing: raise HTTPException(409, "An active rule with this event_code already exists")
    rule = EventCodeRule(event_code=body.event_code, description=body.description, severity=body.severity)
    db.add(rule); db.commit(); db.refresh(rule)
    return {"event_code": rule.event_code, "description": rule.description, "severity": rule.severity}

@app.get("/v1/event-codes")
def list_rules(db: Session = Depends(get_db)):
    rows = db.scalars(select(EventCodeRule).where(EventCodeRule.active.is_(True)).order_by(EventCodeRule.event_code)).all()
    return [{"event_code": r.event_code, "description": r.description, "severity": r.severity} for r in rows]

@app.delete("/v1/event-codes/{event_code}", status_code=204)
def delete_rule(event_code: str, db: Session = Depends(get_db)):
    code = event_code.strip().upper()
    rule = db.scalar(select(EventCodeRule).where(EventCodeRule.event_code == code, EventCodeRule.active.is_(True)))
    if not rule: raise HTTPException(404, "Event code rule not found")
    rule.active = False; db.commit(); return Response(status_code=204)

@app.post("/v1/tasks", status_code=201)
def create_task(body: TaskCreate, db: Session = Depends(get_db)):
    if body.machine_id not in MACHINES: raise HTTPException(404, "Unknown machine")
    task = Task(machine_id=body.machine_id, start_at=body.start_at.astimezone(timezone.utc),
                stop_at=body.stop_at.astimezone(timezone.utc), interval_minutes=body.interval_minutes)
    db.add(task); db.commit(); db.refresh(task); return task_dict(task)

@app.get("/v1/tasks")
def list_tasks(db: Session = Depends(get_db)):
    return [task_dict(t) for t in db.scalars(select(Task).where(Task.deleted.is_(False)).order_by(Task.id)).all()]

@app.get("/v1/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task: raise HTTPException(404, "Task not found")
    return task_dict(task)

@app.patch("/v1/tasks/{task_id}/pause")
def pause_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task: raise HTTPException(404, "Task not found")
    if task.status == "ACTIVE": task.status = "PAUSED"; db.commit()
    return task_dict(task)

@app.patch("/v1/tasks/{task_id}/resume")
def resume_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task: raise HTTPException(404, "Task not found")
    if task.status == "PAUSED":
        task.status = "COMPLETED" if datetime.now(timezone.utc) >= task.stop_at.replace(tzinfo=task.stop_at.tzinfo or timezone.utc) else "ACTIVE"
        db.commit()
    return task_dict(task)

@app.delete("/v1/tasks/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if not task: raise HTTPException(404, "Task not found")
    task.status = "DELETED"; task.deleted = True; db.commit()
    return Response(status_code=204)

@app.get("/v1/tasks/{task_id}/executions")
def executions(task_id: int, db: Session = Depends(get_db)):
    if not db.get(Task, task_id): raise HTTPException(404, "Task not found")
    rows = db.scalars(select(Execution).where(Execution.task_id == task_id).order_by(desc(Execution.started_at), desc(Execution.id))).all()
    return [{"execution_id": e.id, "task_id": e.task_id, "started_at": e.started_at,
             "finished_at": e.finished_at, "status": e.status, "file_name": e.file_name,
             "start_cursor": e.start_cursor, "end_cursor": e.end_cursor,
             "records_downloaded": e.records_downloaded, "matching_events_stored": e.matching_events_stored,
             "error_message": e.error_message} for e in rows]

@app.get("/v1/events", response_model=EventsPage)
def list_events(machine_id: str | None = None, event_code: str | None = None,
                severity: str | None = None, start_time: datetime | None = None,
                end_time: datetime | None = None, page: int = Query(1, ge=1),
                page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    if start_time and (start_time.tzinfo is None or start_time.utcoffset() is None): raise HTTPException(422, "start_time must include timezone")
    if end_time and (end_time.tzinfo is None or end_time.utcoffset() is None): raise HTTPException(422, "end_time must include timezone")
    if start_time and end_time and start_time > end_time: raise HTTPException(422, "start_time must not be later than end_time")
    q = select(ProcessedEvent)
    if machine_id: q = q.where(ProcessedEvent.machine_id == machine_id)
    if event_code: q = q.where(ProcessedEvent.event_code == event_code.strip().upper())
    if severity: q = q.where(ProcessedEvent.severity == severity.upper())
    if start_time: q = q.where(ProcessedEvent.timestamp >= start_time.astimezone(timezone.utc))
    if end_time: q = q.where(ProcessedEvent.timestamp <= end_time.astimezone(timezone.utc))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(desc(ProcessedEvent.timestamp), desc(ProcessedEvent.id))
                      .offset((page-1)*page_size).limit(page_size)).all()
    return {"items": [{"event_id": e.id, "machine_id": e.machine_id, "timestamp": e.timestamp,
                       "event_code": e.event_code, "severity": e.severity} for e in rows],
            "total_count": total, "page": page, "page_size": page_size}
