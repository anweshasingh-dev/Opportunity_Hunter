"""A bounded discovery controller with typed tools and an auditable trace."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TypeVar
from uuid import uuid4

from opportunity_hunter.application.ports import (
    ActivityRepository,
    AgentRunRepository,
    OpportunityRepository,
    OpportunitySource,
    ProfileRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.agent import (
    AgentDatum,
    AgentPhase,
    AgentRun,
    AgentRunStatus,
    AgentStep,
    AgentStepStatus,
    AgentValue,
    ToolRisk,
)
from opportunity_hunter.domain.models.opportunity import Opportunity
from opportunity_hunter.domain.services.eligibility import EligibilityEngine
from opportunity_hunter.domain.services.ranking import RankingEngine

T = TypeVar("T")


@dataclass(frozen=True)
class AgentLimits:
    max_steps: int = 5
    max_tool_calls: int = 4
    max_seconds: float = 5.0
    max_cost_usd: float = 0.0

    def __post_init__(self) -> None:
        if self.max_steps < 1 or self.max_tool_calls < 1 or self.max_seconds <= 0:
            raise ValueError("agent limits must be positive")
        if self.max_cost_usd < 0:
            raise ValueError("agent cost limit cannot be negative")


@dataclass(frozen=True)
class AgentTrace:
    run: AgentRun
    steps: tuple[AgentStep, ...]


class AgentRunFailure(RuntimeError):
    """Carries a safe trace so the caller can roll back work and persist the failure."""

    def __init__(self, trace: AgentTrace) -> None:
        super().__init__(trace.run.summary)
        self.trace = trace


class _StepFailure(RuntimeError):
    def __init__(self, phase: AgentPhase, cause: Exception) -> None:
        super().__init__(str(cause))
        self.phase = phase
        self.cause = cause


@dataclass
class _RunContext:
    run_id: str
    started_at: datetime
    started_monotonic: float
    limits: AgentLimits
    steps: list[AgentStep] = field(default_factory=list)
    tool_calls: int = 0


@dataclass(frozen=True)
class _CatalogUpdate:
    records: tuple[Opportunity, ...]
    created: int
    updated: int
    unchanged: int
    preserved_newer: int


def persist_trace(repository: AgentRunRepository, trace: AgentTrace) -> None:
    repository.save(trace.run)
    for step in trace.steps:
        repository.save_step(step)


def _data(**values: AgentValue) -> tuple[AgentDatum, ...]:
    return tuple(AgentDatum(key=key, value=value) for key, value in values.items())


def _safe_error(error: Exception, phase: AgentPhase) -> str:
    if isinstance(error, TimeoutError):
        return "TimeoutError: the agent exceeded its configured run limit."
    if phase == AgentPhase.OBSERVE:
        return f"{type(error).__name__}: trusted source validation failed."
    if phase == AgentPhase.ACT:
        return f"{type(error).__name__}: the catalog update was rejected."
    if phase == AgentPhase.VERIFY:
        return f"{type(error).__name__}: the updated catalog could not be verified."
    return f"{type(error).__name__}: the bounded agent step could not complete."


class DiscoveryAgent:
    """Runs one offline discovery refresh without model or network dependencies."""

    def __init__(
        self,
        *,
        profile_id: str,
        source: OpportunitySource,
        profiles: ProfileRepository,
        opportunities: OpportunityRepository,
        runs: AgentRunRepository,
        activity: ActivityRepository,
        limits: AgentLimits = AgentLimits(),
        now: Callable[[], datetime] | None = None,
        monotonic: Callable[[], float] | None = None,
    ) -> None:
        self.profile_id = profile_id
        self.source = source
        self.profiles = profiles
        self.opportunities = opportunities
        self.runs = runs
        self.activity = activity
        self.limits = limits
        self.now = now or (lambda: datetime.now(timezone.utc))
        self.monotonic = monotonic or time.monotonic

    def run(self, *, as_of: datetime) -> AgentTrace:
        context = _RunContext(
            run_id=str(uuid4()),
            started_at=self.now(),
            started_monotonic=self.monotonic(),
            limits=self.limits,
        )
        try:
            observed = self._step(
                context,
                phase=AgentPhase.OBSERVE,
                tool_name="source.load",
                tool_risk=ToolRisk.READ_ONLY,
                input_data=_data(source=self.source.name),
                action=self._observe,
            )
            self._step(
                context,
                phase=AgentPhase.PLAN,
                input_data=_data(observed_count=len(observed)),
                action=lambda: (
                    None,
                    _data(actions=("catalog.upsert", "catalog.verify", "activity.record")),
                ),
            )
            update = self._step(
                context,
                phase=AgentPhase.ACT,
                tool_name="catalog.upsert",
                tool_risk=ToolRisk.LOCAL_WRITE,
                input_data=_data(candidate_count=len(observed)),
                action=lambda: self._apply(observed),
            )
            verified_count = self._step(
                context,
                phase=AgentPhase.VERIFY,
                tool_name="catalog.verify",
                tool_risk=ToolRisk.READ_ONLY,
                input_data=_data(expected_count=len(update.records)),
                action=lambda: self._verify(update.records, as_of),
            )
            changed = update.created + update.updated
            summary = (
                f"Verified {verified_count} trusted fixture opportunities; "
                f"{changed} catalog records changed"
                + (
                    f" and {update.preserved_newer} newer records were preserved."
                    if update.preserved_newer
                    else "."
                )
            )
            self._step(
                context,
                phase=AgentPhase.UPDATE_STATE,
                tool_name="activity.record",
                tool_risk=ToolRisk.LOCAL_WRITE,
                input_data=_data(profile_id=self.profile_id),
                action=lambda: self._record_activity(summary),
            )
        except _StepFailure as error:
            trace = self._finish(
                context,
                AgentRunStatus.FAILED,
                f"Discovery refresh stopped during {error.phase.value}; existing catalog was preserved.",
            )
            raise AgentRunFailure(trace) from error.cause

        trace = self._finish(context, AgentRunStatus.SUCCEEDED, summary)
        persist_trace(self.runs, trace)
        return trace

    def _step(
        self,
        context: _RunContext,
        *,
        phase: AgentPhase,
        input_data: tuple[AgentDatum, ...],
        action: Callable[[], tuple[T, tuple[AgentDatum, ...]]],
        tool_name: str | None = None,
        tool_risk: ToolRisk | None = None,
    ) -> T:
        try:
            self._guard(context, uses_tool=tool_name is not None)
        except Exception as error:
            raise _StepFailure(phase, error) from error
        if tool_name is not None:
            context.tool_calls += 1
        step_id = str(uuid4())
        sequence = len(context.steps) + 1
        occurred_at = self.now()
        try:
            value, output_data = action()
            self._guard(context, uses_tool=False)
        except Exception as error:
            context.steps.append(AgentStep(
                id=step_id,
                run_id=context.run_id,
                sequence=sequence,
                phase=phase,
                status=AgentStepStatus.FAILED,
                occurred_at=occurred_at,
                tool_name=tool_name,
                tool_risk=tool_risk,
                input_data=input_data,
                error=_safe_error(error, phase),
            ))
            raise _StepFailure(phase, error) from error
        context.steps.append(AgentStep(
            id=step_id,
            run_id=context.run_id,
            sequence=sequence,
            phase=phase,
            status=AgentStepStatus.SUCCEEDED,
            occurred_at=occurred_at,
            tool_name=tool_name,
            tool_risk=tool_risk,
            input_data=input_data,
            output_data=output_data,
        ))
        return value

    def _guard(self, context: _RunContext, *, uses_tool: bool) -> None:
        if len(context.steps) >= context.limits.max_steps:
            raise RuntimeError("step budget exhausted")
        if uses_tool and context.tool_calls >= context.limits.max_tool_calls:
            raise RuntimeError("tool-call budget exhausted")
        if self.monotonic() - context.started_monotonic > context.limits.max_seconds:
            raise TimeoutError("run duration exceeded")

    def _observe(self) -> tuple[tuple[Opportunity, ...], tuple[AgentDatum, ...]]:
        records = self.source.load()
        if not records:
            raise ValueError("trusted source returned no opportunities")
        return records, _data(source=self.source.name, observed_count=len(records))

    def _apply(
        self, records: tuple[Opportunity, ...]
    ) -> tuple[_CatalogUpdate, tuple[AgentDatum, ...]]:
        applied: list[Opportunity] = []
        created = updated = unchanged = preserved = 0
        for candidate in records:
            before = self.opportunities.get(candidate.id)
            self.opportunities.save(candidate)
            after = self.opportunities.get(candidate.id)
            if after is None:
                raise RuntimeError(f"catalog did not retain {candidate.id}")
            applied.append(after)
            if before is None:
                created += 1
            elif after != before:
                updated += 1
            elif before == candidate:
                unchanged += 1
            else:
                preserved += 1
        result = _CatalogUpdate(tuple(applied), created, updated, unchanged, preserved)
        return result, _data(
            created=created,
            updated=updated,
            unchanged=unchanged,
            preserved_newer=preserved,
        )

    def _verify(
        self, records: tuple[Opportunity, ...], as_of: datetime
    ) -> tuple[int, tuple[AgentDatum, ...]]:
        profile = self.profiles.get(self.profile_id)
        if profile is None:
            raise LookupError(f"profile not found: {self.profile_id}")
        ids = {item.id for item in records}
        urls = {item.source.url for item in records}
        if len(ids) != len(records) or len(urls) != len(records):
            raise ValueError("verified catalog contains duplicate identities")
        eligibility = EligibilityEngine()
        ranking = RankingEngine()
        eligible = ranked = 0
        for expected in records:
            stored = self.opportunities.get(expected.id)
            if stored != expected:
                raise ValueError(f"catalog verification failed for {expected.id}")
            evaluation = eligibility.evaluate(profile, stored, as_of=as_of)
            if evaluation.status.value == "eligible":
                eligible += 1
            ranked += ranking.score(profile, stored, evaluation, as_of=as_of) is not None
        return len(records), _data(
            verified_count=len(records), eligible_count=eligible, ranked_count=ranked
        )

    def _record_activity(self, summary: str) -> tuple[None, tuple[AgentDatum, ...]]:
        event = ActivityEvent(
            id=str(uuid4()),
            profile_id=self.profile_id,
            kind=ActivityKind.AGENT_RUN,
            title="Discovery agent completed",
            description=summary,
            occurred_at=self.now(),
        )
        self.activity.save(event)
        return None, _data(activity_id=event.id)

    def _finish(
        self, context: _RunContext, status: AgentRunStatus, summary: str
    ) -> AgentTrace:
        run = AgentRun(
            id=context.run_id,
            profile_id=self.profile_id,
            source_name=self.source.name,
            status=status,
            started_at=context.started_at,
            finished_at=self.now(),
            max_steps=context.limits.max_steps,
            max_tool_calls=context.limits.max_tool_calls,
            max_seconds=context.limits.max_seconds,
            max_cost_usd=context.limits.max_cost_usd,
            steps_completed=len(context.steps),
            tool_calls=context.tool_calls,
            cost_usd=0.0,
            summary=summary,
        )
        return AgentTrace(run=run, steps=tuple(context.steps))
