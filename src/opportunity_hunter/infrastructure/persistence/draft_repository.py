"""SQLite persistence for ordered application draft revisions."""

import sqlite3

from opportunity_hunter.domain.models.draft import ApplicationDraft, DraftStatus


class SQLiteApplicationDraftRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, draft: ApplicationDraft) -> None:
        existing = self.get(draft.id)
        if existing is not None:
            if existing == draft:
                return
            approved_version = ApplicationDraft.model_validate({
                **existing.model_dump(),
                "status": draft.status,
                "approved_at": draft.approved_at,
            })
            if (
                approved_version != draft
                or existing.status != DraftStatus.DRAFT
                or draft.status != DraftStatus.APPROVED
            ):
                raise ValueError("draft revision content cannot be rewritten")
        self.connection.execute(
            "INSERT INTO application_drafts(id, workspace_id, revision, status, created_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET status=excluded.status, payload=excluded.payload",
            (
                draft.id, draft.workspace_id, draft.revision, draft.status.value,
                draft.created_at.isoformat(), draft.model_dump_json(),
            ),
        )

    def get(self, draft_id: str) -> ApplicationDraft | None:
        row = self.connection.execute(
            "SELECT payload FROM application_drafts WHERE id=?", (draft_id,),
        ).fetchone()
        return ApplicationDraft.model_validate_json(row["payload"]) if row else None

    def latest(self, workspace_id: str) -> ApplicationDraft | None:
        row = self.connection.execute(
            "SELECT payload FROM application_drafts WHERE workspace_id=? "
            "ORDER BY revision DESC LIMIT 1", (workspace_id,),
        ).fetchone()
        return ApplicationDraft.model_validate_json(row["payload"]) if row else None

    def list(self, workspace_id: str) -> tuple[ApplicationDraft, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM application_drafts WHERE workspace_id=? "
            "ORDER BY revision DESC", (workspace_id,),
        )
        return tuple(ApplicationDraft.model_validate_json(row["payload"]) for row in rows)
