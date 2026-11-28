"""Idempotent local bookmarks; saving never submits an application."""

import sqlite3
from datetime import datetime

from opportunity_hunter.domain.models.common import aware_datetime


class SQLiteSavedMatchRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, profile_id: str, opportunity_id: str, *, saved_at: datetime) -> None:
        aware_datetime(saved_at)
        self.connection.execute(
            "INSERT INTO saved_matches(profile_id, opportunity_id, saved_at) VALUES (?, ?, ?) "
            "ON CONFLICT(profile_id, opportunity_id) DO NOTHING",
            (profile_id, opportunity_id, saved_at.isoformat()),
        )

    def list_ids(self, profile_id: str) -> tuple[str, ...]:
        rows = self.connection.execute(
            "SELECT opportunity_id FROM saved_matches WHERE profile_id=? ORDER BY opportunity_id",
            (profile_id,),
        )
        return tuple(row["opportunity_id"] for row in rows)

    def remove(self, profile_id: str, opportunity_id: str) -> None:
        self.connection.execute(
            "DELETE FROM saved_matches WHERE profile_id=? AND opportunity_id=?",
            (profile_id, opportunity_id),
        )
