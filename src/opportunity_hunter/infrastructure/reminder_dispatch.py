"""One-shot reminder worker with exact claims, fresh send clocks and a durable heartbeat."""
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Protocol
from opportunity_hunter.application.reminders import ReminderService, reminder_webhook_payload
from opportunity_hunter.domain.models.reminder import ReminderProposal, ReminderStatus
from opportunity_hunter.domain.services.timekeeping import utc_datetime, utc_now
from opportunity_hunter.infrastructure.n8n import N8NConfigurationError, N8NDeliveryError, N8NSettings, N8NWebhookSender
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.application_repository import SQLiteApplicationWorkspaceRepository
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.reminder_repository import SQLiteReminderRepository
from opportunity_hunter.infrastructure.persistence.worker_repository import SQLiteWorkerRepository

class ReminderSender(Protocol):
    def send(self, *, payload: dict[str, object], idempotency_key: str,
             now: datetime | None = None) -> None: ...

@dataclass(frozen=True)
class ReminderDispatchReport:
    claimed: int
    delivered: int
    failed: int
    failure_messages: tuple[str, ...] = ()
    expired: int = 0
    skipped: int = 0
    late_count: int = 0
    max_dispatch_delay_seconds: float = 0
    checked_at: datetime | None = None
    finished_at: datetime | None = None

def _service(connection) -> ReminderService:
    return ReminderService(SQLiteApplicationWorkspaceRepository(connection),
        SQLiteOpportunityRepository(connection), SQLiteReminderRepository(connection),
        SQLiteActivityRepository(connection))

def dispatch_due_reminders(database: Database, settings: N8NSettings, *,
    now: datetime | None = None, limit: int = 50, sender: ReminderSender | None = None,
    clock: Callable[[], datetime] | None = None) -> ReminderDispatchReport:
    """An explicit now freezes test time; production samples UTC before each send."""
    if type(limit) is not int or not 1 <= limit <= 200:
        raise ValueError("reminder claim limit must be between 1 and 200")
    if now is not None:
        now = utc_datetime(now)
    read_clock = clock or ((lambda: now) if now is not None else utc_now)
    def current() -> datetime:
        value = read_clock()
        assert value is not None
        return utc_datetime(value)
    started_at = current()
    database.initialize()
    with database.transaction() as connection:
        run = SQLiteWorkerRepository(connection).start(started_at)
    claimed: tuple[ReminderProposal, ...] = ()
    delivered = expired = skipped = late_count = 0
    max_delay = 0.0
    failures: list[str] = []
    checked_at = current()

    def finish(error_code: str | None = None) -> datetime:
        finished_at = current()
        with database.transaction() as connection:
            SQLiteWorkerRepository(connection).save(replace(run,
                status="failed" if error_code or failures else "completed",
                finished_at=finished_at, claimed=len(claimed), accepted_by_n8n=delivered,
                failed=len(failures) + int(error_code is not None), expired=expired, skipped=skipped,
                late_count=late_count, max_dispatch_delay_seconds=max_delay, error_code=error_code))
        return finished_at

    try:
        if not settings.enabled:
            raise N8NConfigurationError("Automatic reminders require N8N_WEBHOOK_URL and N8N_WEBHOOK_SECRET.")
        with database.transaction() as connection:
            connection.execute("BEGIN IMMEDIATE")
            service = _service(connection)
            rows = connection.execute("SELECT DISTINCT profile_id,workspace_id FROM reminder_proposals").fetchall()
            for row in rows:
                service.invalidate_stale(row["profile_id"], row["workspace_id"], now=checked_at)
            for profile_id in {row["profile_id"] for row in rows}:
                expired += len(service.expire(profile_id, now=checked_at))
            claimed = SQLiteReminderRepository(connection).claim_due(now=checked_at, limit=limit)
        delivery_sender = sender or N8NWebhookSender(settings)
        for proposal in claimed:
            attempted_at = current()
            with database.transaction() as connection:
                reason = _service(connection).stale_reason(proposal)
                if utc_datetime(proposal.deadline_at) <= attempted_at:
                    reason = "The deadline passed before this delivery attempt."
                    expired += 1
                if reason:
                    SQLiteReminderRepository(connection).save(ReminderProposal.model_validate({
                        **proposal.model_dump(), "status": ReminderStatus.EXPIRED,
                        "delivery_claimed": False, "automatic_delivery": False, "invalidation_reason": reason}))
            if reason:
                skipped += 1
                continue
            # Re-read after source verification/DB contention as well as between sends.
            attempted_at = current()
            if utc_datetime(proposal.deadline_at) <= attempted_at:
                with database.transaction() as connection:
                    SQLiteReminderRepository(connection).save(ReminderProposal.model_validate({
                        **proposal.model_dump(), "status": ReminderStatus.EXPIRED,
                        "delivery_claimed": False, "automatic_delivery": False,
                        "invalidation_reason": "The deadline passed before this delivery attempt."}))
                expired += 1
                skipped += 1
                continue
            if proposal.remind_at is not None and attempted_at < utc_datetime(proposal.remind_at):
                # The clock moved backwards. No network operation has started, so rearm safely.
                with database.transaction() as connection:
                    SQLiteReminderRepository(connection).save(ReminderProposal.model_validate({
                        **proposal.model_dump(), "delivery_claimed": False, "automatic_delivery": True}))
                skipped += 1
                continue
            if proposal.remind_at is not None:
                delay = max(0.0, (attempted_at - utc_datetime(proposal.remind_at)).total_seconds())
                late_count += int(delay > 0)
                max_delay = max(max_delay, delay)
            try:
                delivery_sender.send(payload=reminder_webhook_payload(proposal),
                    idempotency_key=proposal.idempotency_key, now=attempted_at)
            except (N8NConfigurationError, N8NDeliveryError) as error:
                delivery_error = str(error)
                failures.append(f"{proposal.id}: {delivery_error}")
            else:
                delivery_error = None
                delivered += 1
            with database.transaction() as connection:
                _service(connection).record_delivery(proposal.profile_id, proposal.id,
                    delivered=delivery_error is None, error=delivery_error,
                    now=current(), attempted_at=attempted_at)
    except Exception:
        finish("worker_aborted")
        raise
    finished_at = finish()
    return ReminderDispatchReport(claimed=len(claimed), delivered=delivered,
        failed=len(failures), failure_messages=tuple(failures), expired=expired, skipped=skipped,
        late_count=late_count, max_dispatch_delay_seconds=max_delay,
        checked_at=checked_at, finished_at=finished_at)
