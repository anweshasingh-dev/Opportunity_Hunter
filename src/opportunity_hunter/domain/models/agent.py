"""Persistable agent runs and structured, sanitized step records."""

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import Field, StrictBool, StrictFloat, StrictInt, StrictStr, field_validator, model_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime

AgentValue = StrictStr | StrictInt | StrictFloat | StrictBool | tuple[StrictStr, ...] | None


class AgentPhase(StrEnum):
    OBSERVE = "observe"
    PLAN = "plan"
    ACT = "act"
    VERIFY = "verify"
    UPDATE_STATE = "update_state"


class AgentRunStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    PARTIAL = "partial"
    STOPPED = "stopped"


class AgentStepStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class ToolRisk(StrEnum):
    READ_ONLY = "read_only"
    LOCAL_WRITE = "local_write"
    EXTERNAL_WRITE = "external_write"


class AgentDatum(DomainModel):
    key: Identifier
    value: AgentValue


class AgentStep(DomainModel):
    id: Identifier
    run_id: Identifier
    sequence: int = Field(ge=1, strict=True)
    phase: AgentPhase
    status: AgentStepStatus
    occurred_at: datetime
    tool_name: NonEmptyText | None = None
    tool_risk: ToolRisk | None = None
    input_data: tuple[AgentDatum, ...] = ()
    output_data: tuple[AgentDatum, ...] = ()
    error: NonEmptyText | None = None

    _validate_timestamp = field_validator("occurred_at")(aware_datetime)

    @model_validator(mode="after")
    def validate_tool_and_status(self) -> Self:
        if (self.tool_name is None) != (self.tool_risk is None):
            raise ValueError("tool name and risk must be supplied together")
        if self.status == AgentStepStatus.FAILED and self.error is None:
            raise ValueError("failed agent steps require a sanitized error")
        if self.status == AgentStepStatus.SUCCEEDED and self.error is not None:
            raise ValueError("successful agent steps cannot contain an error")
        for data in (self.input_data, self.output_data):
            if len({item.key for item in data}) != len(data):
                raise ValueError("structured agent data keys must be unique")
        return self


class AgentRun(DomainModel):
    id: Identifier
    profile_id: Identifier
    source_name: NonEmptyText
    status: AgentRunStatus
    started_at: datetime
    finished_at: datetime
    max_steps: int = Field(ge=1, strict=True)
    max_tool_calls: int = Field(ge=1, strict=True)
    max_seconds: float = Field(gt=0, strict=True)
    max_cost_usd: float = Field(ge=0, strict=True)
    steps_completed: int = Field(ge=0, strict=True)
    tool_calls: int = Field(ge=0, strict=True)
    cost_usd: float = Field(ge=0, strict=True)
    summary: NonEmptyText

    @field_validator("started_at", "finished_at")
    @classmethod
    def validate_timestamp(cls, value: datetime) -> datetime:
        return aware_datetime(value)

    @model_validator(mode="after")
    def validate_limits(self) -> Self:
        if self.finished_at < self.started_at:
            raise ValueError("agent run cannot finish before it starts")
        if self.steps_completed > self.max_steps:
            raise ValueError("agent run exceeded its step budget")
        if self.tool_calls > self.max_tool_calls:
            raise ValueError("agent run exceeded its tool-call budget")
        if self.cost_usd > self.max_cost_usd:
            raise ValueError("agent run exceeded its cost budget")
        return self
