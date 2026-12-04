
from datetime import datetime, timezone, timedelta


def test_rule_normalization_duplicate_delete_reregister(client):
    body = {"event_code": " temp_high ", "severity": "CRITICAL"}
    assert client.post("/v1/event-codes", json=body).status_code == 201
    assert client.post("/v1/event-codes", json=body).status_code == 409
    assert client.get("/v1/event-codes").json()[0]["event_code"] == "TEMP_HIGH"
    assert client.delete("/v1/event-codes/TEMP_HIGH").status_code == 204
    assert client.post("/v1/event-codes", json=body).status_code == 201


def test_task_validation_and_lifecycle(client):
    start = datetime.now(timezone.utc) + timedelta(minutes=5)
    stop = start + timedelta(days=1)

    body = {
        "machine_id": "ETCH-001",
        "start_at": start.isoformat(),
        "stop_at": stop.isoformat(),
        "interval_minutes": 5,
    }

    assert client.post(
        "/v1/tasks",
        json={**body, "interval_minutes": 0}
    ).status_code == 422

    assert client.post(
        "/v1/tasks",
        json={**body, "start_at": "2026-01-01T00:00:00"}
    ).status_code == 422

    created = client.post("/v1/tasks", json=body)
    assert created.status_code == 201

    task_id = created.json()["task_id"]

    assert client.patch(
        f"/v1/tasks/{task_id}/pause"
    ).json()["status"] == "PAUSED"

    assert client.patch(
        f"/v1/tasks/{task_id}/resume"
    ).json()["status"] == "ACTIVE"

    assert client.delete(
        f"/v1/tasks/{task_id}"
    ).status_code == 204

    assert client.get(
        f"/v1/tasks/{task_id}"
    ).json()["status"] == "DELETED"


def test_simulator_snapshot_contract(client):
    from app.simulator import generate_one

    generate_one("ETCH-001", "TEMP_HIGH")

    result = client.post(
        "/v1/simulator/download",
        json={
            "machine_id": "ETCH-001",
            "last_processed_cursor": 0
        }
    )

    assert result.status_code == 200

    meta = result.json()
    csv = client.get(meta["download_url"]).text

    assert "cursor,timestamp,event_code" in csv
    assert meta["start_cursor"] == 1
    assert meta["end_cursor"] == 1

    assert client.post(
        "/v1/simulator/download",
        json={
            "machine_id": "ETCH-001",
            "last_processed_cursor": 1
        }
    ).status_code == 204

    assert client.post(
        "/v1/simulator/download",
        json={
            "machine_id": "BAD",
            "last_processed_cursor": 0
        }
    ).status_code == 404

    assert client.post(
        "/v1/simulator/download",
        json={
            "machine_id": "ETCH-001",
            "last_processed_cursor": -1
        }
    ).status_code == 422


def test_event_filters_pagination_and_inclusive_time(client):
    from app.models import ProcessedEvent

    db = client.app.state.TestingSession()
    stamp = datetime(2026, 1, 1, tzinfo=timezone.utc)

    db.add_all([
        ProcessedEvent(
            machine_id="ETCH-001",
            cursor=i,
            timestamp=stamp,
            event_code="TEMP_HIGH",
            severity="CRITICAL"
        )
        for i in (1, 2, 3)
    ])

    db.commit()
    db.close()

    result = client.get(
        "/v1/events",
        params={
            "event_code": " temp_high ",
            "start_time": "2026-01-01T00:00:00Z",
            "end_time": "2026-01-01T00:00:00Z",
            "page": 2,
            "page_size": 2
        }
    )

    assert result.status_code == 200
    assert result.json()["total_count"] == 3
    assert len(result.json()["items"]) == 1
