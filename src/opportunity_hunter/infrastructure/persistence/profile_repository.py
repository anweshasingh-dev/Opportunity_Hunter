"""Current profile storage with immutable historical versions."""

import sqlite3

from opportunity_hunter.domain.models.profile import UserProfile
from opportunity_hunter.infrastructure.persistence.errors import VersionConflictError


class SQLiteProfileRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, profile: UserProfile) -> None:
        payload = profile.model_dump_json()
        existing = self.get(profile.id, profile.version)
        if existing is not None and existing != profile:
            raise VersionConflictError("increment profile.version before changing existing facts")
        latest = self.get(profile.id)
        if latest is not None and latest.version > profile.version:
            if existing == profile:
                return
            raise VersionConflictError("cannot replace a newer profile with an older version")
        self.connection.execute(
            "INSERT INTO profiles(id, version, payload) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET version=excluded.version, payload=excluded.payload",
            (profile.id, profile.version, payload),
        )
        self.connection.execute(
            "INSERT INTO profile_versions(profile_id, version, payload) VALUES (?, ?, ?) "
            "ON CONFLICT(profile_id, version) DO NOTHING",
            (profile.id, profile.version, payload),
        )

    def get(self, profile_id: str, version: int | None = None) -> UserProfile | None:
        if version is None:
            row = self.connection.execute(
                "SELECT payload FROM profiles WHERE id=?", (profile_id,)
            ).fetchone()
        else:
            row = self.connection.execute(
                "SELECT payload FROM profile_versions WHERE profile_id=? AND version=?",
                (profile_id, version),
            ).fetchone()
        return UserProfile.model_validate_json(row["payload"]) if row else None
