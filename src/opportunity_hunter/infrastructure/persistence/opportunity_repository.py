"""Opportunity upserts, source history and category filtering."""

import sqlite3

from opportunity_hunter.domain.models.opportunity import Opportunity, OpportunityType
from opportunity_hunter.infrastructure.persistence.errors import (
    DuplicateOpportunityError, SnapshotConflictError,
)


class SQLiteOpportunityRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, opportunity: Opportunity) -> None:
        previous = self.connection.execute(
            "SELECT opportunity_id, payload FROM source_snapshots WHERE id=?",
            (opportunity.source.id,),
        ).fetchone()
        if previous and (
            previous["opportunity_id"] != opportunity.id
            or Opportunity.model_validate_json(previous["payload"]) != opportunity
        ):
            raise SnapshotConflictError("use a new snapshot ID when content or rules change")
        duplicate = self.connection.execute(
            "SELECT id FROM opportunities WHERE canonical_url=? AND id<>?",
            (opportunity.source.url, opportunity.id),
        ).fetchone()
        if duplicate:
            raise DuplicateOpportunityError(f"source URL already belongs to {duplicate['id']}")
        current = self.get(opportunity.id)
        if current and current.source.retrieved_at > opportunity.source.retrieved_at:
            if previous:
                return
            raise SnapshotConflictError("a historical snapshot cannot replace the latest record")
        payload = opportunity.model_dump_json()
        self.connection.execute(
            "INSERT INTO opportunities(id, category, canonical_url, payload) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET category=excluded.category, "
            "canonical_url=excluded.canonical_url, payload=excluded.payload",
            (opportunity.id, opportunity.category.value, opportunity.source.url, payload),
        )
        self.connection.execute(
            "INSERT INTO source_snapshots"
            "(id, opportunity_id, source_url, retrieved_at, content_hash, payload) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(id) DO NOTHING",
            (opportunity.source.id, opportunity.id, opportunity.source.url,
             opportunity.source.retrieved_at.isoformat(), opportunity.source.content_hash, payload),
        )
        self.connection.execute(
            "DELETE FROM eligibility_criteria WHERE opportunity_id=?", (opportunity.id,)
        )
        self.connection.executemany(
            "INSERT INTO eligibility_criteria(opportunity_id, id, position, payload) "
            "VALUES (?, ?, ?, ?)",
            [(opportunity.id, item.id, index, item.model_dump_json())
             for index, item in enumerate(opportunity.criteria)],
        )

    def get(self, opportunity_id: str) -> Opportunity | None:
        row = self.connection.execute(
            "SELECT payload FROM opportunities WHERE id=?", (opportunity_id,)
        ).fetchone()
        return Opportunity.model_validate_json(row["payload"]) if row else None

    def get_by_url(self, url: str) -> Opportunity | None:
        row = self.connection.execute(
            "SELECT payload FROM opportunities WHERE canonical_url=?", (url,)
        ).fetchone()
        return Opportunity.model_validate_json(row["payload"]) if row else None

    def list(self, category: OpportunityType | None = None) -> tuple[Opportunity, ...]:
        if category is None:
            rows = self.connection.execute("SELECT payload FROM opportunities ORDER BY id")
        else:
            rows = self.connection.execute(
                "SELECT payload FROM opportunities WHERE category=? ORDER BY id", (category.value,)
            )
        return tuple(Opportunity.model_validate_json(row["payload"]) for row in rows)

    def get_snapshot(self, snapshot_id: str) -> Opportunity | None:
        row = self.connection.execute(
            "SELECT payload FROM source_snapshots WHERE id=?", (snapshot_id,)
        ).fetchone()
        return Opportunity.model_validate_json(row["payload"]) if row else None
