"""Immutable evaluation records linked to profile and source versions."""

import sqlite3

from opportunity_hunter.domain.models.eligibility import EligibilityEvaluation


class SQLiteEvaluationRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, evaluation: EligibilityEvaluation) -> None:
        existing = self.get(evaluation.id)
        if existing is not None:
            if existing != evaluation:
                raise ValueError("evaluation records are immutable; create a new evaluation")
            return
        self.connection.execute(
            "INSERT INTO evaluations(id, profile_id, profile_version, opportunity_id, "
            "snapshot_id, evaluated_at, payload) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (evaluation.id, evaluation.profile_id, evaluation.profile_version,
             evaluation.opportunity_id, evaluation.snapshot_id,
             evaluation.evaluated_at.isoformat(), evaluation.model_dump_json()),
        )

    def get(self, evaluation_id: str) -> EligibilityEvaluation | None:
        row = self.connection.execute(
            "SELECT payload FROM evaluations WHERE id=?", (evaluation_id,)
        ).fetchone()
        return EligibilityEvaluation.model_validate_json(row["payload"]) if row else None
