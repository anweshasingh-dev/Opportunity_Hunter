"""SQLite activity history."""

import sqlite3

from opportunity_hunter.domain.models.activity import ActivityEvent


class SQLiteActivityRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, event: ActivityEvent) -> None:
        self.connection.execute(
            "INSERT INTO activity_events(id, profile_id, occurred_at, payload) VALUES (?, ?, ?, ?)",
            (event.id, event.profile_id, event.occurred_at.isoformat(), event.model_dump_json()),
        )

    def list(self, profile_id: str, limit: int = 50) -> tuple[ActivityEvent, ...]:
        if not 1 <= limit <= 200:
            raise ValueError("activity limit must be between 1 and 200")
        rows = self.connection.execute(
            "SELECT payload FROM activity_events WHERE profile_id=? "
            "ORDER BY occurred_at DESC, rowid DESC LIMIT ?", (profile_id, limit),
        )
        return tuple(ActivityEvent.model_validate_json(row["payload"]) for row in rows)
