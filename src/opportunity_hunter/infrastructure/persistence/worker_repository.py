"""Durable worker heartbeat and counters, without notification content or secrets."""
from dataclasses import asdict, dataclass
from datetime import datetime
import json
import sqlite3
from uuid import uuid4
from opportunity_hunter.domain.services.timekeeping import utc_datetime

@dataclass(frozen=True)
class WorkerRun:
    id: str
    started_at: datetime
    status: str = "running"
    finished_at: datetime | None = None
    claimed: int = 0
    accepted_by_n8n: int = 0
    failed: int = 0
    expired: int = 0
    skipped: int = 0
    late_count: int = 0
    max_dispatch_delay_seconds: float = 0
    error_code: str | None = None

class SQLiteWorkerRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, run: WorkerRun) -> None:
        payload = asdict(run)
        payload["started_at"] = utc_datetime(run.started_at).isoformat()
        payload["finished_at"] = utc_datetime(run.finished_at).isoformat() if run.finished_at else None
        self.connection.execute(
            "INSERT INTO reminder_worker_runs(id, started_at, finished_at, status, payload) VALUES(?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET finished_at=excluded.finished_at,status=excluded.status,payload=excluded.payload",
            (run.id, payload["started_at"], payload["finished_at"], run.status, json.dumps(payload)))

    def start(self, now: datetime) -> WorkerRun:
        run = WorkerRun(str(uuid4()), utc_datetime(now))
        self.save(run)
        return run

    def latest(self) -> WorkerRun | None:
        exists = self.connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='reminder_worker_runs'").fetchone()
        if not exists:
            return None
        row = self.connection.execute(
            "SELECT payload FROM reminder_worker_runs ORDER BY started_at DESC,rowid DESC LIMIT 1").fetchone()
        if row is None:
            return None
        data = json.loads(row["payload"])
        data["started_at"] = datetime.fromisoformat(data["started_at"])
        data["finished_at"] = datetime.fromisoformat(data["finished_at"]) if data["finished_at"] else None
        return WorkerRun(**data)
