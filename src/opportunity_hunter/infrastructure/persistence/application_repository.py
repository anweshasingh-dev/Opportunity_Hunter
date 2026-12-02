"""SQLite persistence for application workspaces and ordered checklist items."""

import sqlite3

from opportunity_hunter.domain.models.application import ApplicationWorkspace, ChecklistItem


class SQLiteApplicationWorkspaceRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, workspace: ApplicationWorkspace) -> None:
        self.connection.execute(
            "INSERT INTO application_workspaces"
            "(id, profile_id, profile_version, opportunity_id, snapshot_id, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET profile_version=excluded.profile_version, "
            "snapshot_id=excluded.snapshot_id, updated_at=excluded.updated_at",
            (workspace.id, workspace.profile_id, workspace.profile_version,
             workspace.opportunity_id, workspace.snapshot_id,
             workspace.created_at.isoformat(), workspace.updated_at.isoformat()),
        )
        self.connection.execute("DELETE FROM checklist_items WHERE workspace_id=?", (workspace.id,))
        self.connection.executemany(
            "INSERT INTO checklist_items(id, workspace_id, position, state, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            [(item.id, workspace.id, position, item.state.value, item.model_dump_json())
             for position, item in enumerate(workspace.checklist)],
        )

    def get(self, workspace_id: str) -> ApplicationWorkspace | None:
        row = self.connection.execute(
            "SELECT * FROM application_workspaces WHERE id=?", (workspace_id,),
        ).fetchone()
        return self._load(row) if row else None

    def get_for_opportunity(
        self, profile_id: str, opportunity_id: str,
    ) -> ApplicationWorkspace | None:
        row = self.connection.execute(
            "SELECT * FROM application_workspaces WHERE profile_id=? AND opportunity_id=?",
            (profile_id, opportunity_id),
        ).fetchone()
        return self._load(row) if row else None

    def list(self, profile_id: str) -> tuple[ApplicationWorkspace, ...]:
        rows = self.connection.execute(
            "SELECT * FROM application_workspaces WHERE profile_id=? "
            "ORDER BY updated_at DESC, id",
            (profile_id,),
        )
        return tuple(self._load(row) for row in rows)

    def _load(self, row: sqlite3.Row) -> ApplicationWorkspace:
        item_rows = self.connection.execute(
            "SELECT payload FROM checklist_items WHERE workspace_id=? ORDER BY position",
            (row["id"],),
        )
        return ApplicationWorkspace.model_validate({
            "id": row["id"],
            "profile_id": row["profile_id"],
            "profile_version": row["profile_version"],
            "opportunity_id": row["opportunity_id"],
            "snapshot_id": row["snapshot_id"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "checklist": tuple(ChecklistItem.model_validate_json(item["payload"]) for item in item_rows),
        })
