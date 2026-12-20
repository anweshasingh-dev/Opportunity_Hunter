"""SQLite persistence and atomic claiming for approved reminder proposals."""

import sqlite3
from datetime import datetime
from opportunity_hunter.domain.services.timekeeping import stored_instant, utc_datetime

from opportunity_hunter.domain.models.reminder import ReminderProposal, ReminderStatus

ALLOWED_TRANSITIONS = {
    (ReminderStatus.PROPOSED, ReminderStatus.APPROVED),
    (ReminderStatus.PROPOSED, ReminderStatus.DENIED),
    (ReminderStatus.PROPOSED, ReminderStatus.EXPIRED),
    (ReminderStatus.APPROVED, ReminderStatus.EXPIRED),
}


class SQLiteReminderRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        connection.create_function("reminder_instant", 1, stored_instant, deterministic=True)

    def save(self, proposal: ReminderProposal) -> None:
        existing = self.get(proposal.id)
        if existing is not None:
            if existing == proposal:
                return
            if existing.status != proposal.status and (
                existing.status, proposal.status,
            ) not in ALLOWED_TRANSITIONS:
                raise ValueError(
                    f"a reminder cannot move from {existing.status.value} to "
                    f"{proposal.status.value}"
                )
        duplicate = self.get_by_idempotency_key(proposal.idempotency_key)
        if duplicate is not None and duplicate.id != proposal.id:
            raise ValueError("this reminder payload already has a proposal")
        self.connection.execute(
            "INSERT INTO reminder_proposals"
            "(id, profile_id, workspace_id, opportunity_id, deadline_id, deadline_at, "
            "status, idempotency_key, created_at, remind_at, automatic_delivery, "
            "delivery_attempts, delivery_claimed, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET status=excluded.status, "
            "remind_at=excluded.remind_at, automatic_delivery=excluded.automatic_delivery, "
            "delivery_attempts=excluded.delivery_attempts, delivery_claimed=excluded.delivery_claimed, "
            "payload=excluded.payload",
            (
                proposal.id, proposal.profile_id, proposal.workspace_id,
                proposal.opportunity_id, proposal.deadline_id,
                proposal.deadline_at.isoformat(), proposal.status.value,
                proposal.idempotency_key, proposal.created_at.isoformat(),
                proposal.remind_at.isoformat() if proposal.remind_at else None,
                int(proposal.automatic_delivery), proposal.delivery_attempts, int(proposal.delivery_claimed),
                proposal.model_dump_json(),
            ),
        )

    def get(self, proposal_id: str) -> ReminderProposal | None:
        row = self.connection.execute(
            "SELECT payload FROM reminder_proposals WHERE id=?", (proposal_id,),
        ).fetchone()
        return ReminderProposal.model_validate_json(row["payload"]) if row else None

    def get_by_idempotency_key(self, key: str) -> ReminderProposal | None:
        row = self.connection.execute(
            "SELECT payload FROM reminder_proposals WHERE idempotency_key=?", (key,),
        ).fetchone()
        return ReminderProposal.model_validate_json(row["payload"]) if row else None

    def list_for_workspace(self, workspace_id: str) -> tuple[ReminderProposal, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM reminder_proposals WHERE workspace_id=? "
            "ORDER BY reminder_instant(deadline_at), reminder_instant(created_at), id",
            (workspace_id,),
        )
        return tuple(ReminderProposal.model_validate_json(row["payload"]) for row in rows)

    def list_for_profile(self, profile_id: str) -> tuple[ReminderProposal, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM reminder_proposals WHERE profile_id=? "
            "ORDER BY reminder_instant(created_at) DESC, id",
            (profile_id,),
        )
        return tuple(ReminderProposal.model_validate_json(row["payload"]) for row in rows)

    def claim_due(
        self, *, now: datetime, limit: int = 50,
    ) -> tuple[ReminderProposal, ...]:
        """Disarm and return due reminders in one write statement.

        The claim happens before any network call, so overlapping workers cannot
        send the same reminder. A crashed worker leaves the reminder disarmed for
        deliberate manual recovery instead of an unsafe automatic retry.
        """
        now = utc_datetime(now)
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError("reminder claim limit must be between 1 and 200")
        rows = self.connection.execute(
            "UPDATE reminder_proposals SET automatic_delivery=0, delivery_claimed=1 "
            "WHERE id IN ("
            "SELECT id FROM reminder_proposals "
            "WHERE status=? AND automatic_delivery=1 AND delivery_attempts=0 AND delivery_claimed=0 "
            "AND remind_at IS NOT NULL AND reminder_instant(remind_at)<=reminder_instant(?) AND reminder_instant(deadline_at)>reminder_instant(?) "
            "ORDER BY reminder_instant(remind_at), reminder_instant(created_at), id LIMIT ?"
            ") AND automatic_delivery=1 RETURNING payload",
            (ReminderStatus.APPROVED.value, now.isoformat(), now.isoformat(), limit),
        ).fetchall()
        claimed: list[ReminderProposal] = []
        for row in rows:
            proposal = ReminderProposal.model_validate_json(row["payload"])
            updated = ReminderProposal.model_validate({
                **proposal.model_dump(), "automatic_delivery": False, "delivery_claimed": True,
            })
            self.connection.execute(
                "UPDATE reminder_proposals SET payload=? WHERE id=?",
                (updated.model_dump_json(), updated.id),
            )
            claimed.append(updated)
        return tuple(sorted(
            claimed,
            key=lambda item: (item.remind_at or item.deadline_at, item.created_at, item.id),
        ))


    def claim_delivery(self, proposal_id: str, *, now: datetime) -> ReminderProposal | None:
        """Atomically reserve one manual attempt; allow one initial attempt and one retry."""
        now = utc_datetime(now)
        row = self.connection.execute(
            "UPDATE reminder_proposals SET automatic_delivery=0, delivery_claimed=1 "
            "WHERE id=? AND status=? AND delivery_claimed=0 AND delivery_attempts<2 "
            "AND reminder_instant(deadline_at)>reminder_instant(?) RETURNING payload",
            (proposal_id, ReminderStatus.APPROVED.value, now.isoformat()),
        ).fetchone()
        if row is None:
            return None
        proposal = ReminderProposal.model_validate_json(row["payload"])
        if proposal.delivered_at is not None:
            self.connection.execute(
                "UPDATE reminder_proposals SET delivery_claimed=0 WHERE id=?", (proposal.id,),
            )
            return None
        updated = ReminderProposal.model_validate({
            **proposal.model_dump(), "automatic_delivery": False, "delivery_claimed": True,
        })
        self.save(updated)
        return updated

    def schedule_counts(self, *, now: datetime) -> dict[str, int]:
        at = utc_datetime(now).isoformat()
        row = self.connection.execute(
            "SELECT COUNT(*) AS armed,"
            "SUM(CASE WHEN reminder_instant(remind_at)<=reminder_instant(?) "
            "AND reminder_instant(deadline_at)>reminder_instant(?) THEN 1 ELSE 0 END) AS due,"
            "SUM(CASE WHEN reminder_instant(deadline_at)<=reminder_instant(?) THEN 1 ELSE 0 END) AS expired_armed "
            "FROM reminder_proposals WHERE status='approved' AND automatic_delivery=1 "
            "AND delivery_claimed=0 AND delivery_attempts=0", (at, at, at)).fetchone()
        return {key: int(row[key] or 0) for key in ("armed", "due", "expired_armed")}
