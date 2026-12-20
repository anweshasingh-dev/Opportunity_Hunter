"""Local reminder proposals that require explicit human approval."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import NAMESPACE_URL, uuid4, uuid5

from opportunity_hunter.application.ports import (
    ActivityRepository,
    ApplicationWorkspaceRepository,
    OpportunityRepository,
    ReminderRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.application import ApplicationWorkspace, ChecklistItemState
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.services.timekeeping import utc_datetime
from opportunity_hunter.domain.models.opportunity import (
    DeadlinePolicy,
    Opportunity,
    OpportunityDeadline,
)
from opportunity_hunter.domain.models.reminder import (
    ReminderProposal,
    ReminderStatus,
    reminder_idempotency_key,
    reminder_payload_hash,
)


class ReminderError(ValueError):
    """A safe, user-facing reminder state or validation failure."""


@dataclass(frozen=True)
class ReminderDeliveryResult:
    proposal: ReminderProposal
    delivery_error: str | None = None


def build_reminder_message(
    workspace: ApplicationWorkspace, opportunity: Opportunity, deadline: OpportunityDeadline,
) -> tuple[str, str]:
    """Freeze the exact subject and message shown for approval."""
    missing = workspace.count(ChecklistItemState.MISSING)
    ready = workspace.count(ChecklistItemState.READY)
    completed = workspace.count(ChecklistItemState.COMPLETED)
    remaining = [
        item for item in workspace.checklist if item.state != ChecklistItemState.COMPLETED
    ]
    subject = f"Reminder: {opportunity.title} — {deadline.label}"
    lines = [
        f"Application: {opportunity.title}",
        f"Provider: {opportunity.provider}",
        f"Deadline: {deadline.label} — {deadline.at.isoformat()}",
        f"Checklist: {missing} missing, {ready} ready, {completed} completed.",
    ]
    if remaining:
        lines.append("Remaining items:")
        lines.extend(
            f"- {item.label} ({item.state.value})" for item in remaining
        )
    else:
        lines.append("Every checklist item is marked completed.")
    lines.extend((
        f"Source: {opportunity.source.url}",
        "Prepared locally. Verify the source before applying.",
    ))
    return subject, "\n".join(lines)


def reminder_webhook_payload(proposal: ReminderProposal) -> dict[str, object]:
    """Minimal delivery payload; no profile facts or credentials are included."""
    return {
        "schema_version": "1.1",
        "proposal_id": proposal.id,
        "workspace_id": proposal.workspace_id,
        "opportunity_id": proposal.opportunity_id,
        "deadline_id": proposal.deadline_id,
        "deadline_at": proposal.deadline_at.isoformat(),
        "remind_at": proposal.remind_at.isoformat() if proposal.remind_at else None,
        "subject": proposal.subject,
        "message": proposal.message,
        "payload_hash": proposal.payload_hash,
        "idempotency_key": proposal.idempotency_key,
    }


class ReminderService:
    def __init__(
        self,
        workspaces: ApplicationWorkspaceRepository,
        opportunities: OpportunityRepository,
        reminders: ReminderRepository,
        activity: ActivityRepository,
    ) -> None:
        self.workspaces = workspaces
        self.opportunities = opportunities
        self.reminders = reminders
        self.activity = activity

    def propose(
        self, profile_id: str, workspace_id: str, deadline_id: str, *, now: datetime,
        lead_time: timedelta = timedelta(days=3),
    ) -> ReminderProposal:
        aware_datetime(now)
        if not timedelta(hours=1) <= lead_time <= timedelta(days=30):
            raise ReminderError("Choose a reminder lead time between 1 hour and 30 days.")
        workspace = self.workspaces.get(workspace_id)
        if workspace is None or workspace.profile_id != profile_id:
            raise ReminderError("The application workspace is unavailable.")
        opportunity = self.opportunities.get(workspace.opportunity_id)
        if opportunity is None:
            raise ReminderError("The opportunity for this application is unavailable.")
        deadline = next(
            (item for item in opportunity.deadlines if item.id == deadline_id), None,
        )
        if deadline is None:
            raise ReminderError("Choose a deadline recorded for this opportunity.")
        if (
            opportunity.deadline_policy != DeadlinePolicy.FIXED
            or opportunity.primary_deadline_id != deadline.id
        ):
            raise ReminderError(
                "Reminders require the listing's reviewed primary deadline. "
                "Rolling or unknown availability cannot be scheduled."
            )
        if utc_datetime(deadline.at) <= utc_datetime(now):
            raise ReminderError("This deadline has already passed; no reminder can be prepared.")
        # Keep the target stable even when it is already in the past. In that
        # case the approved reminder is simply due on the worker's next run.
        self.invalidate_stale(profile_id, workspace_id, now=now)
        # A day means 24 elapsed hours even across DST; retain the source offset in the approved payload.
        remind_at = (utc_datetime(deadline.at) - lead_time).astimezone(deadline.at.tzinfo)
        subject, message = build_reminder_message(workspace, opportunity, deadline)
        payload_hash = reminder_payload_hash(
            profile_id=profile_id, workspace_id=workspace.id,
            opportunity_id=opportunity.id, deadline_id=deadline.id,
            deadline_at=deadline.at, subject=subject, message=message,
            remind_at=remind_at, source_snapshot_id=opportunity.source.id,
        )
        key = reminder_idempotency_key(workspace.id, deadline.id, payload_hash)
        existing = self.reminders.get_by_idempotency_key(key)
        if existing is not None:
            return existing
        proposal = ReminderProposal(
            id=str(uuid5(
                NAMESPACE_URL,
                f"reminder:{profile_id}:{workspace.id}:{deadline.id}:{payload_hash}",
            )),
            profile_id=profile_id,
            workspace_id=workspace.id,
            opportunity_id=opportunity.id,
            deadline_id=deadline.id,
            deadline_label=deadline.label,
            source_snapshot_id=opportunity.source.id,
            deadline_at=deadline.at,
            subject=subject,
            message=message,
            payload_hash=payload_hash,
            idempotency_key=key,
            status=ReminderStatus.PROPOSED,
            created_at=now,
            remind_at=remind_at,
        )
        self.reminders.save(proposal)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=ActivityKind.REMINDER_PROPOSED,
            title="Reminder proposed",
            description=(
                f"{proposal.subject}\nNothing has been sent. Review and approve this exact "
                "message first."
            ),
            occurred_at=now,
        ))
        return proposal

    def review(
        self, profile_id: str, proposal_id: str, *, approved: bool, now: datetime,
        automatic_delivery: bool = False,
    ) -> ReminderProposal:
        aware_datetime(now)
        if automatic_delivery and not approved:
            raise ReminderError("Only an approved reminder can be scheduled for delivery.")
        proposal = self._owned(profile_id, proposal_id)
        if self.stale_reason(proposal):
            raise ReminderError("This reminder is outdated. Prepare and review a fresh proposal.")
        if proposal.status != ReminderStatus.PROPOSED:
            raise ReminderError("Only a proposed reminder can be reviewed.")
        if utc_datetime(proposal.deadline_at) <= utc_datetime(now):
            expired = ReminderProposal.model_validate({
                **proposal.model_dump(), "status": ReminderStatus.EXPIRED,
            })
            self.reminders.save(expired)
            raise ReminderError("This deadline has already passed; the reminder is expired.")
        updated = ReminderProposal.model_validate({
            **proposal.model_dump(),
            "status": ReminderStatus.APPROVED if approved else ReminderStatus.DENIED,
            "reviewed_at": now,
            "automatic_delivery": automatic_delivery,
        })
        self.reminders.save(updated)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=ActivityKind.REMINDER_APPROVED if approved else ActivityKind.REMINDER_DENIED,
            title="Reminder approved locally" if approved else "Reminder denied",
            description=(
                f"{updated.subject}\n"
                + (
                    (
                        f"The exact payload is approved and scheduled for automatic delivery "
                        f"at {updated.remind_at.isoformat()}."
                        if automatic_delivery and updated.remind_at is not None else
                        "The exact payload is approved. Delivery is a separate explicit action."
                    )
                    if approved else "No message will be sent for this proposal."
                )
            ),
            occurred_at=now,
        ))
        return updated

    def expire(self, profile_id: str, *, now: datetime) -> tuple[ReminderProposal, ...]:
        aware_datetime(now)
        expired: list[ReminderProposal] = []
        for proposal in self.reminders.list_for_profile(profile_id):
            if (
                proposal.status in {ReminderStatus.PROPOSED, ReminderStatus.APPROVED}
                and proposal.delivered_at is None
                and not proposal.delivery_claimed
                and utc_datetime(proposal.deadline_at) <= utc_datetime(now)
            ):
                updated = ReminderProposal.model_validate({
                    **proposal.model_dump(),
                    "status": ReminderStatus.EXPIRED,
                    "automatic_delivery": False,
                })
                self.reminders.save(updated)
                expired.append(updated)
        return tuple(expired)

    def list_for_workspace(
        self, profile_id: str, workspace_id: str, *, now: datetime,
    ) -> tuple[ReminderProposal, ...]:
        workspace = self.workspaces.get(workspace_id)
        if workspace is None or workspace.profile_id != profile_id:
            raise ReminderError("The application workspace is unavailable.")
        self.invalidate_stale(profile_id, workspace_id, now=now)
        self.expire(profile_id, now=now)
        return self.reminders.list_for_workspace(workspace_id)

    def record_delivery(
        self, profile_id: str, proposal_id: str, *, delivered: bool,
        now: datetime, error: str | None = None, attempted_at: datetime | None = None,
    ) -> ReminderProposal:
        aware_datetime(now)
        attempt = utc_datetime(attempted_at or now)
        if attempt > utc_datetime(now):
            raise ReminderError("Delivery completion cannot precede its attempt.")
        proposal = self._owned(profile_id, proposal_id)
        if proposal.status != ReminderStatus.APPROVED:
            raise ReminderError("Only an approved reminder can be delivered.")
        if proposal.delivered_at is not None:
            return proposal
        if proposal.delivery_attempts >= 2:
            raise ReminderError("The initial delivery and one manual retry have already been used.")
        safe_error = None
        if not delivered:
            safe_error = " ".join((error or "Delivery failed safely.").split())[:500]
        updated = ReminderProposal.model_validate({
            **proposal.model_dump(),
            "delivery_requested": True,
            "delivery_attempts": proposal.delivery_attempts + 1,
            "delivery_attempted_at": attempt,
            "delivered_at": now if delivered else None,
            "delivery_error": safe_error,
            "automatic_delivery": False,
            "delivery_claimed": False,
        })
        self.reminders.save(updated)
        self.activity.save(ActivityEvent(
            id=str(uuid4()),
            profile_id=profile_id,
            kind=(
                ActivityKind.REMINDER_DELIVERED if delivered
                else ActivityKind.REMINDER_DELIVERY_FAILED
            ),
            title="Reminder accepted by n8n" if delivered else "Reminder delivery failed",
            description=(
                f"{updated.subject}\n"
                + (
                    "The signed webhook accepted the approved payload."
                    if delivered else
                    f"The reminder remains approved locally. {safe_error}"
                )
            ),
            occurred_at=now,
        ))
        return updated

    def stale_reason(self, proposal: ReminderProposal) -> str | None:
        workspace = self.workspaces.get(proposal.workspace_id)
        opportunity = self.opportunities.get(proposal.opportunity_id)
        if workspace is None or opportunity is None:
            return "The application or opportunity is unavailable."
        if opportunity.source.kind == "email" and opportunity.verified_official_source is None:
            return "This email listing needs official-source verification."
        if workspace.snapshot_id != opportunity.source.id or (
            proposal.source_snapshot_id is not None and proposal.source_snapshot_id != opportunity.source.id
        ):
            return "The official source changed. Review the updated application and prepare a new reminder."
        deadline = opportunity.primary_deadline
        if deadline is None or deadline.id != proposal.deadline_id or utc_datetime(deadline.at) != utc_datetime(proposal.deadline_at):
            return "The reviewed primary deadline changed."
        subject, message = build_reminder_message(workspace, opportunity, deadline)
        if (subject, message) != (proposal.subject, proposal.message):
            return "The application checklist or reminder content changed."
        return None

    def invalidate_stale(self, profile_id: str, workspace_id: str, *, now: datetime) -> None:
        for proposal in self.reminders.list_for_workspace(workspace_id):
            if (
                proposal.profile_id != profile_id or proposal.delivered_at is not None
                or proposal.delivery_claimed
                or proposal.status not in {ReminderStatus.PROPOSED, ReminderStatus.APPROVED}
            ):
                continue
            reason = self.stale_reason(proposal)
            if reason is None:
                continue
            self.reminders.save(ReminderProposal.model_validate({
                **proposal.model_dump(), "status": ReminderStatus.EXPIRED,
                "automatic_delivery": False, "invalidation_reason": reason,
            }))
            self.activity.save(ActivityEvent(
                id=str(uuid4()), profile_id=profile_id, kind=ActivityKind.REMINDER_DENIED,
                title="Outdated reminder invalidated", description=reason, occurred_at=now,
            ))

    def _owned(self, profile_id: str, proposal_id: str) -> ReminderProposal:
        proposal = self.reminders.get(proposal_id)
        if proposal is None or proposal.profile_id != profile_id:
            raise ReminderError("The reminder proposal is unavailable.")
        return proposal
