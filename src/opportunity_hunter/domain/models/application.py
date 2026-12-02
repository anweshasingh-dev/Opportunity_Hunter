"""Persisted application workspaces and evidence-aware checklist items."""

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import Field, field_validator, model_validator

from opportunity_hunter.domain.models.common import (
    DomainModel,
    Identifier,
    NonEmptyText,
    aware_datetime,
)
from opportunity_hunter.domain.models.profile import ProfileField


class ChecklistItemState(StrEnum):
    MISSING = "missing"
    READY = "ready"
    COMPLETED = "completed"


class ChecklistItemKind(StrEnum):
    REQUIREMENT = "requirement"
    DEADLINE = "deadline"
    UNRESOLVED_REQUIREMENT = "unresolved_requirement"
    UNRESOLVED_DEADLINE = "unresolved_deadline"


class ChecklistItem(DomainModel):
    id: Identifier
    kind: ChecklistItemKind
    label: NonEmptyText
    description: NonEmptyText
    state: ChecklistItemState
    source_excerpt: NonEmptyText | None = None
    missing_profile_field: ProfileField | None = None
    due_at: datetime | None = None

    @field_validator("due_at")
    @classmethod
    def validate_due_at(cls, value: datetime | None) -> datetime | None:
        return aware_datetime(value) if value is not None else None

    @model_validator(mode="after")
    def validate_missing_evidence(self) -> Self:
        if self.missing_profile_field is not None and self.state != ChecklistItemState.MISSING:
            raise ValueError("a missing profile field requires a missing checklist state")
        return self


class ApplicationWorkspace(DomainModel):
    id: Identifier
    profile_id: Identifier
    profile_version: int = Field(ge=1, strict=True)
    opportunity_id: Identifier
    snapshot_id: Identifier
    created_at: datetime
    updated_at: datetime
    checklist: tuple[ChecklistItem, ...]

    @field_validator("created_at", "updated_at")
    @classmethod
    def validate_timestamps(cls, value: datetime) -> datetime:
        return aware_datetime(value)

    @model_validator(mode="after")
    def validate_workspace(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("workspace update time cannot precede creation")
        if not self.checklist:
            raise ValueError("an application workspace requires at least one checklist item")
        if len({item.id for item in self.checklist}) != len(self.checklist):
            raise ValueError("checklist item IDs must be unique")
        return self

    @property
    def missing_profile_fields(self) -> tuple[ProfileField, ...]:
        fields: list[ProfileField] = []
        for field in (
            item.missing_profile_field
            for item in self.checklist
            if item.missing_profile_field is not None
        ):
            if field not in fields:
                fields.append(field)
        return tuple(fields)

    def count(self, state: ChecklistItemState) -> int:
        return sum(item.state == state for item in self.checklist)
