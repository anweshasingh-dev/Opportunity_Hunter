"""Bounded, sanitized runtime tracing shared by live discovery steps."""

from collections.abc import Callable
from datetime import datetime
from time import monotonic
from math import isfinite
from typing import TypeVar
from uuid import uuid4

from opportunity_hunter.application.discovery_agent import AgentTrace
from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.agent import (
    AgentDatum, AgentPhase, AgentRun, AgentRunStatus, AgentStep, AgentStepStatus, ToolRisk,
)
from opportunity_hunter.domain.models.discovery import DiscoveryRequest

T = TypeVar("T")


class DiscoveryStopped(RuntimeError):
    pass


class DiscoveryTrace:
    def __init__(
        self, profile_id: str, request: DiscoveryRequest, *,
        now: Callable[[], datetime], clock: Callable[[], float] = monotonic,
    ) -> None:
        self.profile_id, self.request, self.now, self.clock = profile_id, request, now, clock
        self.id, self.started_at, self.started = str(uuid4()), now(), clock()
        self.steps: list[AgentStep] = []
        self.calls = 0
        self.reserved = 0.0
        self.estimated_cost = 0.0
        self.stop_reason: str | None = None
        self.max_calls = request.limits.max_search_calls + 3 * request.limits.max_pages + 4

    @property
    def remaining(self) -> float:
        return max(0.0, self.request.limits.max_seconds - (self.clock() - self.started))

    def guard(self) -> None:
        if self.remaining <= 0 or self.calls >= self.max_calls or len(self.steps) >= 30:
            self.stop_reason = "The run reached its time or tool-call limit."
            raise DiscoveryStopped(self.stop_reason)

    def record(
        self, phase: AgentPhase, *, tool: str | None = None,
        inputs: tuple[AgentDatum, ...] = (), outputs: tuple[AgentDatum, ...] = (),
        error: str | None = None,
    ) -> None:
        self.steps.append(AgentStep(
            id=str(uuid4()), run_id=self.id, sequence=len(self.steps) + 1,
            phase=phase, status=AgentStepStatus.FAILED if error else AgentStepStatus.SUCCEEDED,
            occurred_at=self.now(), tool_name=tool,
            tool_risk=ToolRisk.READ_ONLY if tool else None,
            input_data=inputs, output_data=outputs, error=error,
        ))

    def call(
        self, phase: AgentPhase, tool: str, inputs: tuple[AgentDatum, ...],
        action: Callable[[], T], describe: Callable[[T], tuple[AgentDatum, ...]],
    ) -> T:
        self.guard()
        self.calls += 1
        try:
            result = action()
            self.record(phase, tool=tool, inputs=inputs, outputs=describe(result))
            return result
        except Exception as error:
            message = str(error) if isinstance(error, ExtractionError) else "The discovery tool failed safely."
            self.record(phase, tool=tool, inputs=inputs, error=message)
            raise ExtractionError(message) from None

    def reserve(self, amount: float) -> None:
        if not isfinite(amount) or amount <= 0 or self.reserved + amount > self.request.limits.max_cost_usd:
            self.stop_reason = "The run reached its preflight model token-cost budget."
            raise DiscoveryStopped(self.stop_reason)
        self.reserved += amount

    def finish(self, count: int) -> AgentTrace:
        errors = sum(step.status == AgentStepStatus.FAILED for step in self.steps)
        if self.stop_reason:
            status = AgentRunStatus.STOPPED
        elif errors:
            status = AgentRunStatus.PARTIAL if count else AgentRunStatus.FAILED
        else:
            status = AgentRunStatus.SUCCEEDED
        summary = f"Live discovery prepared {count} candidates for review; {errors} failed steps."
        if self.stop_reason:
            summary += " " + self.stop_reason
        self.record(AgentPhase.UPDATE_STATE, outputs=(
            AgentDatum(key="candidates_staged", value=count),
            AgentDatum(key="reserved_model_cost_usd", value=round(self.reserved, 8)),
        ))
        return AgentTrace(run=AgentRun(
            id=self.id, profile_id=self.profile_id, source_name="live discovery",
            status=status, started_at=self.started_at, finished_at=self.now(),
            max_steps=32, max_tool_calls=self.max_calls,
            max_seconds=self.request.limits.max_seconds,
            max_cost_usd=self.request.limits.max_cost_usd,
            steps_completed=len(self.steps), tool_calls=self.calls,
            cost_usd=min(self.estimated_cost, self.reserved), summary=summary,
        ), steps=tuple(self.steps))
