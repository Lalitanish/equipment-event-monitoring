import os
from dataclasses import dataclass

@dataclass
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./equipment.db")
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
    simulator_url: str = os.getenv("SIMULATOR_URL", "http://api:8000")
    simulator_interval_seconds: int = int(os.getenv("SIMULATOR_INTERVAL_SECONDS", "2"))
    beat_poll_seconds: int = int(os.getenv("BEAT_POLL_SECONDS", "5"))

settings = Settings()
