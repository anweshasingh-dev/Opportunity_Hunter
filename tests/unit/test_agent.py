"""Agent audit records reject incomplete tools and over-budget runs."""

import unittest
from datetime import datetime, timezone

from pydantic import ValidationError

from opportunity_hunter.domain.models.agent import (
    AgentPhase,
    AgentRun,
    AgentRunStatus,
    AgentStep,
    AgentStepStatus,
    ToolRisk,
)


class AgentModelTests(unittest.TestCase):
    def test_tool_name_and_risk_are_an_atomic_pair(self) -> None:
        with self.assertRaisesRegex(ValidationError, "name and risk"):
            AgentStep(
                id="step-1",
                run_id="run-1",
                sequence=1,
                phase=AgentPhase.OBSERVE,
                status=AgentStepStatus.SUCCEEDED,
                occurred_at=datetime.now(timezone.utc),
                tool_name="source.load",
            )

    def test_run_cannot_claim_more_work_than_its_budget(self) -> None:
        now = datetime.now(timezone.utc)
        with self.assertRaisesRegex(ValidationError, "step budget"):
            AgentRun(
                id="run-1",
                profile_id="student-demo",
                source_name="trusted fixtures",
                status=AgentRunStatus.SUCCEEDED,
                started_at=now,
                finished_at=now,
                max_steps=1,
                max_tool_calls=1,
                max_seconds=1.0,
                max_cost_usd=0.0,
                steps_completed=2,
                tool_calls=1,
                cost_usd=0.0,
                summary="Finished",
            )

    def test_failed_step_requires_a_sanitized_error(self) -> None:
        with self.assertRaisesRegex(ValidationError, "sanitized error"):
            AgentStep(
                id="step-1",
                run_id="run-1",
                sequence=1,
                phase=AgentPhase.ACT,
                status=AgentStepStatus.FAILED,
                occurred_at=datetime.now(timezone.utc),
                tool_name="catalog.upsert",
                tool_risk=ToolRisk.LOCAL_WRITE,
            )
