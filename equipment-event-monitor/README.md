# Scheduled Equipment Event Monitoring API

A FastAPI backend that simulates equipment events, schedules polling tasks with Celery/Redis, stores events matching active operator rules, and exposes execution history and event queries.

## Stack
- Python 3.12
- FastAPI 0.115.6 / Pydantic 2.10.4
- SQLAlchemy 2.0.36
- SQLite (persistent Docker volume; PostgreSQL can be substituted)
- Celery 5.4 + Redis 7
- Pytest 8.3

## Run with Docker Compose

Prerequisites: Docker Desktop with Compose v2.

```bash
docker compose up --build
```

API: http://localhost:8000  
Swagger UI: http://localhost:8000/docs  
Health: http://localhost:8000/health

The Compose stack contains one API process (which owns the simulator generator), Redis, one Celery worker and one Celery Beat scheduler. Do not scale the API service horizontally: simulator state and immutable snapshots are currently held in API-process memory.

## Run locally

```bash
py -3.12 -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env   # Windows; use cp on macOS/Linux
uvicorn app.main:app --reload
```

For scheduled processing locally, run Redis, then in separate terminals:

```bash
celery -A app.celery_app.celery_app worker --loglevel=INFO
celery -A app.celery_app.celery_app beat --loglevel=INFO
```

## Tests

```bash
pytest -q
```

Normal tests use an isolated in-memory SQLite database and do not require Redis. Celery dispatch and HTTP worker processing can be exercised as integration tests by running the Compose stack.

## End-to-end API example

Register a code:

```bash
curl -X POST http://localhost:8000/v1/event-codes \
  -H "Content-Type: application/json" \
  -d '{"event_code":"TEMP_HIGH","description":"Temperature above limit","severity":"CRITICAL"}'
```

Create a five-minute task (timestamps must include a timezone):

```bash
curl -X POST http://localhost:8000/v1/tasks \
  -H "Content-Type: application/json" \
  -d '{"machine_id":"ETCH-001","start_at":"2026-12-04T00:00:00Z","stop_at":"2026-12-05T00:00:00Z","interval_minutes":5}'
```

List tasks and inspect executions:

```bash
curl http://localhost:8000/v1/tasks
curl http://localhost:8000/v1/tasks/1/executions
curl "http://localhost:8000/v1/events?machine_id=ETCH-001&severity=CRITICAL&page=1&page_size=20"
```

## API contract

- `POST /v1/simulator/download`; `GET /v1/simulator/files/{file_name}`
- `POST`, `GET`, `DELETE /v1/event-codes`
- `POST`, `GET /v1/tasks`; `GET /v1/tasks/{task_id}`
- `PATCH /v1/tasks/{task_id}/pause`; `PATCH /v1/tasks/{task_id}/resume`
- `DELETE /v1/tasks/{task_id}` (soft delete)
- `GET /v1/tasks/{task_id}/executions`
- `GET /v1/events` with machine_id, event_code, severity, start_time, end_time, page and page_size filters

## Design decisions and assumptions

1. Simulator generation runs every two seconds for each configured machine (`ETCH-001`, `ETCH-081`). Event distribution is weighted across `TEMP_HIGH`, `MOTOR_FAILURE`, `PRESSURE_LOW`, `VIBRATION`, and `NOISE_17`; the latter demonstrates unregistered/noise events. Cursors are per-machine, start at one, and snapshots contain at most 500 rows.
2. Snapshot CSV is generated once and cached by filename; subsequent reads return the same content. Simulator rows and snapshots are in memory and reset on API restart. This is intentionally a small local take-home implementation, not durable simulator infrastructure.
3. Event-code rules are soft-deleted. Active codes are unique at application level; historical processed-event severity is copied at processing time. Rules added after a task cursor has passed an event do not backfill that event.
4. Event identity is `(machine_id, cursor)` with a database unique constraint. Matching event inserts and cursor advancement share one transaction. Unregistered events advance the cursor but are not stored. A successful empty download is recorded as `SKIPPED`.
5. Celery Beat polls every five seconds. Due slots are anchored to `start_at`; the worker checks active status and start/stop boundaries before processing. Resume preserves cursor. Tasks are soft-deleted and their execution history remains.
6. Retries: the worker records a failed attempt and does not advance the cursor. Celery task retries are not automatically enabled in this starter; a later scheduled due slot can attempt again. This caps retries implicitly to one attempt per due slot.
7. The API returns task status and cursor as useful operational diagnostics. The scheduler's five-second poll interval aims to discover due work promptly, but scheduling jitter and queue load can exceed the assignment's approximate 30-second target.
8. SQLite is chosen to keep local setup simple. For concurrent production workers, use PostgreSQL and a database-backed distributed task lock to prevent overlapping executions. Missed slots are not replayed as a burst: only the current due window is dispatched.

## Known limitations to review

- The simulator is intentionally in-memory and is not crash-durable; a restart resets its event stream.
- The starter does not implement a distributed per-task lock. Multiple Beat dispatches or multiple workers may overlap. The unique event key protects duplicate stored rows, but cursor races should be addressed before production use.
- Compose uses SQLite on a shared volume for simplicity. PostgreSQL is recommended for multi-worker deployments.
- The due-window implementation is deliberately simple and should be strengthened with persisted last-dispatched-slot tracking for strict scheduler semantics.
- The included tests cover API validation and core simulator/rule/task/filter contracts. Add focused worker integration tests for external HTTP failures, transaction rollback, cursor idempotency, and Celery dispatch before final submission.

## AI-use disclosure

AI assistance was used to draft the initial project structure, implementation, tests, and documentation from the supplied assignment. The author should personally run the tests, inspect and understand every module, verify behavior against the assignment, improve the worker/scheduler edge cases, and disclose any further changes made. Do not claim unperformed testing or review.

## Security

No credentials or secrets are required. `.env` is ignored by Git; `.env.example` contains safe local defaults. Do not commit real credentials, private company source code, or internal data.
