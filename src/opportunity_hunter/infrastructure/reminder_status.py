"""Read-only scheduler diagnostics; a heartbeat does not prove email delivery."""
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from opportunity_hunter.domain.services.timekeeping import utc_datetime
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.reminder_repository import SQLiteReminderRepository
from opportunity_hunter.infrastructure.persistence.worker_repository import SQLiteWorkerRepository, WorkerRun

@dataclass(frozen=True)
class WorkerStatus:
    armed: int = 0
    due: int = 0
    expired_armed: int = 0
    last_run: WorkerRun | None = None
    schema_upgrade_required: bool = False

    def as_dict(self, *, now: datetime) -> dict:
        result = asdict(self)
        run = self.last_run
        if run is not None:
            result["last_run"]["started_at"] = run.started_at.isoformat()
            result["last_run"]["finished_at"] = run.finished_at.isoformat() if run.finished_at else None
        result["heartbeat_stale"] = (
            run is None or utc_datetime(now) - utc_datetime(run.finished_at or run.started_at) > timedelta(minutes=10))
        return result

def read_worker_status(database: Database, *, now: datetime) -> WorkerStatus:
    utc_datetime(now)
    if not database.path.is_file():
        return WorkerStatus()
    with database.readonly() as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version < 10:
            return WorkerStatus(schema_upgrade_required=True)
        repository = SQLiteReminderRepository(connection)
        counts = repository.schedule_counts(now=now)
        return WorkerStatus(armed=counts["armed"], due=counts["due"], expired_armed=counts["expired_armed"],
                            last_run=SQLiteWorkerRepository(connection).latest())
