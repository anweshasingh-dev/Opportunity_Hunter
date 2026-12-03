"""SQLite persistence for confirmed special-note preferences."""

import sqlite3

from opportunity_hunter.domain.models.preferences import UserPreferences


class SQLitePreferenceRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, preferences: UserPreferences) -> None:
        existing = self.get(preferences.profile_id)
        if existing is not None and existing.version == preferences.version:
            if existing != preferences:
                raise ValueError("increment preference version before changing confirmed preferences")
        if existing is not None and existing.version > preferences.version:
            if existing == preferences:
                return
            raise ValueError("cannot replace newer preferences with an older version")
        self.connection.execute(
            "INSERT INTO profile_preferences(profile_id, version, updated_at, payload) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(profile_id) DO UPDATE SET "
            "version=excluded.version, updated_at=excluded.updated_at, payload=excluded.payload",
            (preferences.profile_id, preferences.version,
             preferences.updated_at.isoformat(), preferences.model_dump_json()),
        )

    def get(self, profile_id: str) -> UserPreferences | None:
        row = self.connection.execute(
            "SELECT payload FROM profile_preferences WHERE profile_id=?", (profile_id,),
        ).fetchone()
        return UserPreferences.model_validate_json(row["payload"]) if row else None
