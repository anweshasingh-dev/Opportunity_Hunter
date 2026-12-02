"""Persistent candidate queue kept separate from the reviewed catalog."""

import sqlite3

from opportunity_hunter.domain.models.discovery import DiscoveryCandidate


class SQLiteDiscoveryRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, candidate: DiscoveryCandidate) -> None:
        self.connection.execute(
            "INSERT INTO discovery_candidates"
            "(id, run_id, source_url, content_hash, status, created_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT(source_url, content_hash) DO NOTHING",
            (candidate.id, candidate.run_id, candidate.preview.source.url,
             candidate.preview.source.content_hash, candidate.status,
             candidate.created_at.isoformat(), candidate.model_dump_json()),
        )

    def list(self, *, pending_only: bool = True, limit: int = 30) -> tuple[DiscoveryCandidate, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("candidate limit must be between 1 and 100")
        where = "WHERE status='pending'" if pending_only else ""
        rows = self.connection.execute(
            f"SELECT payload, status FROM discovery_candidates {where} ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        )
        return tuple(
            DiscoveryCandidate.model_validate_json(row["payload"]).model_copy(update={"status": row["status"]})
            for row in rows
        )

    def known(self) -> dict[str, set[str]]:
        result: dict[str, set[str]] = {}
        for row in self.connection.execute("SELECT source_url, content_hash FROM discovery_candidates"):
            result.setdefault(row["source_url"], set()).add(row["content_hash"])
        return result

    def mark_imported(self, source_url: str, content_hash: str) -> None:
        self.connection.execute(
            "UPDATE discovery_candidates SET status='imported' WHERE source_url=? AND content_hash=?",
            (source_url, content_hash),
        )

    def dismiss(self, candidate_id: str) -> None:
        self.connection.execute(
            "UPDATE discovery_candidates SET status='dismissed' WHERE id=? AND status='pending'",
            (candidate_id,),
        )
