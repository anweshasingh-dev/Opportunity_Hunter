"""One-shot infrastructure runner for reminders whose scheduled time has arrived."""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from opportunity_hunter.application.reminders import (
    ReminderService,
    reminder_webhook_payload,
)
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.infrastructure.n8n import (
    N8NConfigurationError,
    N8NDeliveryError,
    N8NSettings,
    N8NWebhookSender,
)
from opportunity_hunter.infrastructure.persistence.activity_repository import (
    SQLiteActivityRepository,
)
from opportunity_hunter.infrastructure.persistence.application_repository import (
    SQLiteApplicationWorkspaceRepository,
)
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.opportunity_repository import (
    SQLiteOpportunityRepository,
)
from opportunity_hunter.infrastructure.persistence.reminder_repository import (
    SQLiteReminderRepository,
)


class ReminderSender(Protocol):
    def send(
        self, *, payload: dict[str, object], idempotency_key: str,
        now: datetime | None = None,
    ) -> None: ...


@dataclass(frozen=True)
class ReminderDispatchReport:
    claimed: int
    delivered: int
    failed: int
    failure_messages: tuple[str, ...] = ()


def dispatch_due_reminders(
    database: Database, settings: N8NSettings, *, now: datetime, limit: int = 50,
    sender: ReminderSender | None = None,
) -> ReminderDispatchReport:
    """Claim each due reminder once, then deliver outside the database transaction."""
    aware_datetime(now)
    if not settings.enabled:
        raise N8NConfigurationError(
            "Automatic reminders require N8N_WEBHOOK_URL and N8N_WEBHOOK_SECRET."
        )
    database.initialize()
    with database.transaction() as connection:
        service = ReminderService(
            SQLiteApplicationWorkspaceRepository(connection), SQLiteOpportunityRepository(connection),
            SQLiteReminderRepository(connection), SQLiteActivityRepository(connection),
        )
        for row in connection.execute("SELECT DISTINCT profile_id, workspace_id FROM reminder_proposals").fetchall():
            service.invalidate_stale(row["profile_id"], row["workspace_id"], now=now)
        claimed = SQLiteReminderRepository(connection).claim_due(now=now, limit=limit)

    delivery_sender = sender or N8NWebhookSender(settings)
    delivered = 0
    failures: list[str] = []
    for proposal in claimed:
        with database.transaction() as connection:
            service = ReminderService(
                SQLiteApplicationWorkspaceRepository(connection), SQLiteOpportunityRepository(connection),
                SQLiteReminderRepository(connection), SQLiteActivityRepository(connection),
            )
            reason = service.stale_reason(proposal)
            if reason:
                from opportunity_hunter.domain.models.reminder import ReminderProposal, ReminderStatus
                SQLiteReminderRepository(connection).save(ReminderProposal.model_validate({
                    **proposal.model_dump(), "status": ReminderStatus.EXPIRED,
                    "delivery_claimed": False, "invalidation_reason": reason,
                }))
        if reason:
            failures.append(f"{proposal.id}: {reason}")
            continue
        try:
            delivery_sender.send(
                payload=reminder_webhook_payload(proposal),
                idempotency_key=proposal.idempotency_key,
                now=now,
            )
        except (N8NConfigurationError, N8NDeliveryError) as error:
            delivery_error = str(error)
            failures.append(f"{proposal.id}: {delivery_error}")
        else:
            delivery_error = None
            delivered += 1
        with database.transaction() as connection:
            ReminderService(
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteOpportunityRepository(connection),
                SQLiteReminderRepository(connection),
                SQLiteActivityRepository(connection),
            ).record_delivery(
                proposal.profile_id,
                proposal.id,
                delivered=delivery_error is None,
                error=delivery_error,
                now=now,
            )
    return ReminderDispatchReport(
        claimed=len(claimed),
        delivered=delivered,
        failed=len(failures),
        failure_messages=tuple(failures),
    )
