from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

Severity = Literal["INFO", "WARNING", "CRITICAL"]

class RuleCreate(BaseModel):
    event_code: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    severity: Severity = "INFO"
    @field_validator("event_code")
    @classmethod
    def normalize(cls, v): return v.strip().upper()

class TaskCreate(BaseModel):
    machine_id: str
    start_at: datetime
    stop_at: datetime
    interval_minutes: int = Field(gt=0)
    @field_validator("start_at", "stop_at")
    @classmethod
    def timezone_required(cls, v):
        if v.tzinfo is None or v.utcoffset() is None: raise ValueError("timestamp must include a timezone")
        return v
    @model_validator(mode="after")
    def stop_after_start(self):
        if self.stop_at <= self.start_at: raise ValueError("stop_at must be later than start_at")
        return self

class DownloadRequest(BaseModel):
    machine_id: str
    last_processed_cursor: int = Field(ge=0)

class EventOut(BaseModel):
    event_id: int
    machine_id: str
    timestamp: datetime
    event_code: str
    severity: str

class EventsPage(BaseModel):
    items: list[EventOut]
    total_count: int
    page: int
    page_size: int
