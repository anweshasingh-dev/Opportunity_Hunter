"""SQLite persistence for approval-gated reminder proposals."""

import sqlite3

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
            "status, idempotency_key, created_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET status=excluded.status, payload=excluded.payload",
            (
                proposal.id, proposal.profile_id, proposal.workspace_id,
                proposal.opportunity_id, proposal.deadline_id,
                proposal.deadline_at.isoformat(), proposal.status.value,
                proposal.idempotency_key, proposal.created_at.isoformat(),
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
            "ORDER BY deadline_at, created_at, id",
            (workspace_id,),
        )
        return tuple(ReminderProposal.model_validate_json(row["payload"]) for row in rows)

    def list_for_profile(self, profile_id: str) -> tuple[ReminderProposal, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM reminder_proposals WHERE profile_id=? "
            "ORDER BY created_at DESC, id",
            (profile_id,),
        )
        return tuple(ReminderProposal.model_validate_json(row["payload"]) for row in rows)
