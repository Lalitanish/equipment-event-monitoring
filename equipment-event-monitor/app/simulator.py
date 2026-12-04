import csv, io, random, threading
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import PlainTextResponse
from .schemas import DownloadRequest

router = APIRouter(prefix="/v1/simulator", tags=["simulator"])
MACHINES = ("ETCH-001", "ETCH-081")
CODES = ("TEMP_HIGH", "MOTOR_FAILURE", "PRESSURE_LOW", "VIBRATION", "NOISE_17")
_rows = {m: [] for m in MACHINES}
_snapshots = {}
_lock = threading.RLock()
MAX_ROWS = 500

def generate_one(machine_id: str, event_code: str | None = None):
    with _lock:
        row = {"cursor": len(_rows[machine_id]) + 1,
               "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
               "event_code": event_code or random.choices(CODES, weights=[20, 10, 15, 25, 30])[0]}
        _rows[machine_id].append(row)
        return row

def generate_forever(stop_event, interval=2):
    import time
    while not stop_event.is_set():
        for machine in MACHINES: generate_one(machine)
        stop_event.wait(interval)

@router.post("/download")
def download(req: DownloadRequest):
    if req.machine_id not in _rows: raise HTTPException(404, "Unknown machine")
    with _lock:
        rows = [r.copy() for r in _rows[req.machine_id] if r["cursor"] > req.last_processed_cursor][:MAX_ROWS]
        if not rows: return Response(status_code=204)
        start, end = rows[0]["cursor"], rows[-1]["cursor"]
        name = f"{req.machine_id}_{start}_{end}.csv"
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=["cursor", "timestamp", "event_code"])
        writer.writeheader(); writer.writerows(rows)
        _snapshots[name] = buf.getvalue()
        return {"file_name": name, "start_cursor": start, "end_cursor": end,
                "download_url": f"/v1/simulator/files/{name}"}

@router.get("/files/{file_name}", response_class=PlainTextResponse)
def get_file(file_name: str):
    with _lock: content = _snapshots.get(file_name)
    if content is None: raise HTTPException(404, "Snapshot not found")
    return PlainTextResponse(content, media_type="text/csv")
