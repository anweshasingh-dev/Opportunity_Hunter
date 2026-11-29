"""SQLite persistence for concise discovery-agent audit traces."""

import sqlite3

from opportunity_hunter.domain.models.agent import AgentRun, AgentStep


class SQLiteAgentRunRepository:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection

    def save(self, run: AgentRun) -> None:
        self.connection.execute(
            "INSERT INTO agent_runs(id, profile_id, started_at, status, payload) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                run.id,
                run.profile_id,
                run.started_at.isoformat(),
                run.status.value,
                run.model_dump_json(),
            ),
        )

    def save_step(self, step: AgentStep) -> None:
        self.connection.execute(
            "INSERT INTO agent_steps(id, run_id, sequence, phase, occurred_at, payload) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                step.id,
                step.run_id,
                step.sequence,
                step.phase.value,
                step.occurred_at.isoformat(),
                step.model_dump_json(),
            ),
        )

    def get(self, run_id: str) -> AgentRun | None:
        row = self.connection.execute(
            "SELECT payload FROM agent_runs WHERE id=?", (run_id,)
        ).fetchone()
        return AgentRun.model_validate_json(row["payload"]) if row else None

    def list(self, profile_id: str, limit: int = 20) -> tuple[AgentRun, ...]:
        if not 1 <= limit <= 100:
            raise ValueError("agent run limit must be between 1 and 100")
        rows = self.connection.execute(
            "SELECT payload FROM agent_runs WHERE profile_id=? "
            "ORDER BY started_at DESC, rowid DESC LIMIT ?",
            (profile_id, limit),
        )
        return tuple(AgentRun.model_validate_json(row["payload"]) for row in rows)

    def list_steps(self, run_id: str) -> tuple[AgentStep, ...]:
        rows = self.connection.execute(
            "SELECT payload FROM agent_steps WHERE run_id=? ORDER BY sequence", (run_id,)
        )
        return tuple(AgentStep.model_validate_json(row["payload"]) for row in rows)
