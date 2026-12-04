# Scheduled Equipment Event Monitoring System

A containerized equipment monitoring backend built with **FastAPI, SQLAlchemy, Celery, Redis, SQLite, Docker, and Pytest**. The application simulates equipment events, schedules monitoring tasks, downloads event data, applies configurable event-code rules, and stores matching events with execution history.

The application is deployed on **AWS EC2** using Docker Compose.

## 1. Project Overview

Industrial equipment generates events that can indicate operational problems or equipment failures. This project demonstrates an automated monitoring system that periodically collects simulated equipment data and identifies important events based on configurable rules.

The system supports:

- Simulated event generation for multiple machines.
- Configurable event-code rules and severity levels.
- Scheduled equipment monitoring tasks.
- Asynchronous background processing with Celery.
- Redis as the Celery message broker and result backend.
- Event storage and execution history using SQLAlchemy.
- Event filtering and pagination through REST APIs.
- Docker-based deployment.
- Automated API tests using Pytest.

## 2. Technology Stack

| Component | Technology |
|---|---|
| Programming language | Python |
| Backend framework | FastAPI |
| Database ORM | SQLAlchemy 2.x |
| Database | SQLite |
| Background task processing | Celery |
| Message broker | Redis |
| HTTP client | HTTPX |
| Data validation | Pydantic |
| Containerization | Docker |
| Multi-container orchestration | Docker Compose |
| Testing | Pytest |
| Cloud deployment | AWS EC2 |
| Server operating system | Ubuntu |

## 3. System Architecture

```text
              Equipment Event Simulator
                         |
                         v
                 FastAPI Application
                         |
              Simulator Data Download
                         |
                         v
                  Celery Beat
                         |
                  Redis Broker
                         |
                         v
                   Celery Worker
                         |
                 Process Event Data
                         |
               Apply Event-Code Rules
                         |
                         v
                    SQLite DB
                         |
             +-----------+-----------+
             |                       |
             v                       v
        Events API             Execution History
             |                       |
             +-----------+-----------+
                         |
                    API Clients
```

### Docker Compose services

| Service | Responsibility |
|---|---|
| API | Exposes REST endpoints and simulator APIs |
| Redis | Message broker and Celery result backend |
| Worker | Executes background monitoring jobs |
| Beat | Periodically dispatches due monitoring tasks |

All services communicate through Docker's internal network.

Redis is not exposed through a public host port.

## 4. Project Structure

```text
equipment-event-monitor/
│
├── app/
│   ├── __init__.py
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── simulator.py
│   ├── services.py
│   ├── celery_app.py
│   └── worker.py
│
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   └── test_api.py
│
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## 5. Running the Project Locally

### Prerequisites

Install:

- Python 3.12 or later
- Docker Desktop or Docker Engine
- Docker Compose

### Clone the repository

```bash
git clone https://github.com/Lalitanish/equipment-event-monitoring.git

cd equipment-event-monitoring/equipment-event-monitor
```

### Start the application

```bash
docker compose up --build -d
```

This builds the application images and starts the API, Redis, Celery Worker, and Celery Beat services.

### Check running containers

```bash
docker compose ps
```

### Check API health

```bash
curl http://localhost:8000/health
```

Expected response:

```json
{
  "status": "ok"
}
```

### Open API documentation

Visit:

```text
http://localhost:8000/docs
```

FastAPI Swagger UI provides interactive API documentation and allows you to test the endpoints.

## 6. API Endpoints

Base URL:

```text
http://localhost:8000
```

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | API health check |
| POST | `/v1/simulator/download` | Request simulator data |
| GET | `/v1/simulator/files/{file_name}` | Download generated CSV |
| GET | `/v1/event-codes` | List event-code rules |
| POST | `/v1/event-codes` | Create an event-code rule |
| DELETE | `/v1/event-codes/{event_code}` | Delete an event-code rule |
| GET | `/v1/tasks` | List monitoring tasks |
| POST | `/v1/tasks` | Create a monitoring task |
| GET | `/v1/tasks/{task_id}` | Get task details |
| DELETE | `/v1/tasks/{task_id}` | Delete a task |
| PATCH | `/v1/tasks/{task_id}/pause` | Pause a task |
| PATCH | `/v1/tasks/{task_id}/resume` | Resume a task |
| GET | `/v1/tasks/{task_id}/executions` | View execution history |
| GET | `/v1/events` | Retrieve processed events |

Refer to `/docs` for request schemas, parameters, and response formats.

## 7. Example API Requests

### Create an event-code rule

```bash
curl -X POST http://localhost:8000/v1/event-codes \
-H "Content-Type: application/json" \
-d '{
  "event_code": "MOTOR_FAILURE",
  "description": "Motor failure detected in equipment",
  "severity": "CRITICAL"
}'
```

### Create a scheduled monitoring task

Use future UTC timestamps for a new task.

```bash
curl -X POST http://localhost:8000/v1/tasks \
-H "Content-Type: application/json" \
-d '{
  "machine_id": "ETCH-001",
  "start_at": "2027-01-01T10:00:00Z",
  "stop_at": "2027-01-01T11:00:00Z",
  "interval_minutes": 5
}'
```

### Retrieve monitoring tasks

```bash
curl http://localhost:8000/v1/tasks
```

### Pause a monitoring task

```bash
curl -X PATCH http://localhost:8000/v1/tasks/1/pause
```

### Resume a monitoring task

```bash
curl -X PATCH http://localhost:8000/v1/tasks/1/resume
```

### Retrieve execution history

```bash
curl http://localhost:8000/v1/tasks/1/executions
```

### Retrieve processed events

```bash
curl http://localhost:8000/v1/events
```

The events endpoint supports filtering, pagination, and time-based queries.

## 8. Background Processing

The system uses Celery and Redis to process scheduled monitoring tasks asynchronously.

- Celery Beat periodically checks for due tasks.
- Due tasks are dispatched to the Redis broker.
- Celery Worker executes the processing task.
- The worker requests simulator data.
- CSV data is downloaded and validated.
- Configured event-code rules are applied.
- Matching events and execution results are stored in the database.

## 9. Database and Persistence

SQLAlchemy manages database operations.

The Docker Compose deployment uses SQLite with a persistent Docker volume:

```text
sqlite:////data/equipment.db
```

The database volume is shared by the API, Worker, and Beat services.

This allows database records to survive normal container recreation.

The simulator itself maintains generated readings and CSV snapshots in memory. Simulator data is therefore reset when the API process restarts.

## 10. Automated Testing

The project uses Pytest and FastAPI TestClient.

Run tests using:

```bash
docker compose run --rm api pytest -v
```

### Verified test results

**Latest successful test execution: December 2026**

| Test | Result |
|---|---|
| Event rule normalization, duplicate prevention, deletion and re-registration | PASSED |
| Task validation and lifecycle | PASSED |
| Simulator snapshot contract | PASSED |
| Event filtering, pagination and inclusive time filtering | PASSED |

**Final result: 4 passed, 0 failed.**

The test execution also reported deprecation warnings from FastAPI, Starlette, and AnyIO. These warnings did not affect the successful test results.

## 11. AWS EC2 Deployment

The application is deployed on an AWS EC2 instance.

### Deployment details

| Configuration | Value |
|---|---|
| Cloud provider | AWS |
| Service | Amazon EC2 |
| Region | Europe (Stockholm), `eu-north-1` |
| Operating system | Ubuntu |
| Instance type | `c7i-flex.large` |
| Container platform | Docker and Docker Compose |
| API port | 8000 |
| Deployment method | Docker Compose |
| Instance public IPv4 at deployment | `51.21.194.85` |

### Live application URLs

API health endpoint:

http://51.21.194.85:8000/health

Interactive API documentation:

http://51.21.194.85:8000/docs

These URLs are subject to the EC2 instance being running and its public IP remaining unchanged. Access is restricted by the configured EC2 security-group rules.

### Deployment commands

Update the project from GitHub:

```bash
git pull origin main
```

Build the application:

```bash
sudo docker compose build
```

Start the services:

```bash
sudo docker compose up -d
```

Check service status:

```bash
sudo docker compose ps
```

View API logs:

```bash
sudo docker compose logs -f api
```

View worker logs:

```bash
sudo docker compose logs -f worker
```

View scheduler logs:

```bash
sudo docker compose logs -f beat
```

## 12. Security Considerations

- Redis is not mapped to a public host port.
- The EC2 security group allows API access on port 8000 from a restricted source IP.
- Public SSH access on port 22 has been removed.
- AWS Systems Manager Session Manager is used for server administration.
- Production deployments should add authentication, HTTPS, and stronger secrets management before exposing the API to broader audiences.

## 13. Known Limitations and Future Improvements

The current implementation is a working demonstration and has some limitations:

1. **In-memory simulator:** Simulator readings and snapshots are reset when the API process restarts.
2. **Scheduler concurrency:** There is no distributed lock to prevent duplicate task dispatch under concurrent scheduler execution.
3. **Scheduler timing:** Due-task detection uses a short time window and may require refinement for more precise scheduling.
4. **Database choice:** SQLite is suitable for this demonstration, but PostgreSQL would be more appropriate for a larger production deployment.
5. **Automated tests:** The current test suite covers four important API and simulator contracts. Additional worker integration and concurrency tests would improve coverage.
6. **API security:** Authentication and HTTPS are not yet implemented.

### Future enhancements

- PostgreSQL database integration.
- Distributed task locking.
- Persistent simulator data.
- Improved retry and failure handling.
- More comprehensive worker integration tests.
- API authentication and authorization.
- HTTPS and production-grade deployment configuration.
- Monitoring, logging, and alerting dashboards.

## 14. AI Use Disclosure

AI tools were used as development assistance for project scaffolding, code suggestions, debugging, documentation preparation, and deployment troubleshooting.

The project was reviewed, configured, deployed, and tested by the developer. The successful test results and deployment details documented here reflect the actual verification performed during development.

## 15. Conclusion

This project demonstrates an end-to-end scheduled equipment event monitoring backend using Python, FastAPI, SQLAlchemy, Celery, Redis, Docker, and AWS EC2.

It implements simulator data collection, configurable event rules, scheduled task execution, asynchronous processing, event persistence, execution history, and REST API access.

The application has been deployed on AWS EC2, and all four tests in the current automated test suite have passed.

---

**Repository:** https://github.com/Lalitanish/equipment-event-monitoring

**Deployment:** AWS EC2

**API Documentation:** http://51.21.194.85:8000/docs

**Test Status:** 4 passed, 0 failed
