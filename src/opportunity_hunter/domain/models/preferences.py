"""Confirmed user preferences, kept separate from eligibility requirements."""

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
from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType


class WorkModePreference(StrEnum):
    REMOTE = "remote"
    ONSITE = "onsite"
    HYBRID = "hybrid"
    NO_PREFERENCE = "no_preference"
    UNKNOWN = "unknown"


class UserPreferences(DomainModel):
    """Only saved after explicit confirmation; raw notes remain inspectable."""

    profile_id: Identifier
    version: int = Field(ge=1, strict=True)
    raw_notes: NonEmptyText
    priority_categories: tuple[OpportunityType, ...] = ()
    work_mode: WorkModePreference = WorkModePreference.UNKNOWN
    min_hours_per_week: int | None = Field(default=None, ge=1, le=168, strict=True)
    max_hours_per_week: int | None = Field(default=None, ge=1, le=168, strict=True)
    meeting_load: CommunicationLoad = CommunicationLoad.UNSPECIFIED
    confirmed_at: datetime
    updated_at: datetime

    @field_validator("confirmed_at", "updated_at")
    @classmethod
    def validate_timestamps(cls, value: datetime) -> datetime:
        return aware_datetime(value)

    @model_validator(mode="after")
    def validate_preferences(self) -> Self:
        if self.updated_at < self.confirmed_at:
            raise ValueError("preference update time cannot precede confirmation")
        if len(set(self.priority_categories)) != len(self.priority_categories):
            raise ValueError("priority categories must be unique")
        if self.min_hours_per_week is not None and self.max_hours_per_week is not None:
            if self.min_hours_per_week > self.max_hours_per_week:
                raise ValueError("minimum hours cannot exceed maximum hours")
        return self

    @property
    def is_empty(self) -> bool:
        return not (
            self.priority_categories
            or self.work_mode not in {WorkModePreference.UNKNOWN, WorkModePreference.NO_PREFERENCE}
            or self.min_hours_per_week is not None
            or self.max_hours_per_week is not None
            or self.meeting_load != CommunicationLoad.UNSPECIFIED
        )


class PreferenceDraft(DomainModel):
    """Editable parser output; not persisted until the user confirms it."""

    priority_categories: tuple[OpportunityType, ...] = ()
    work_mode: WorkModePreference = WorkModePreference.UNKNOWN
    min_hours_per_week: int | None = Field(default=None, ge=1, le=168, strict=True)
    max_hours_per_week: int | None = Field(default=None, ge=1, le=168, strict=True)
    meeting_load: CommunicationLoad = CommunicationLoad.UNSPECIFIED
    parser_notes: tuple[NonEmptyText, ...] = ()

    @model_validator(mode="after")
    def validate_draft(self) -> Self:
        if self.min_hours_per_week is not None and self.max_hours_per_week is not None:
            if self.min_hours_per_week > self.max_hours_per_week:
                raise ValueError("minimum hours cannot exceed maximum hours")
        if len(set(self.priority_categories)) != len(self.priority_categories):
            raise ValueError("priority categories must be unique")
        return self


class PreferenceStatus(StrEnum):
    ALIGNED = "aligned"
    NOT_ALIGNED = "not_aligned"
    UNKNOWN = "unknown"


class PreferenceCheck(DomainModel):
    key: Identifier
    label: NonEmptyText
    preference: NonEmptyText
    opportunity_value: NonEmptyText | None = None
    status: PreferenceStatus
    explanation: NonEmptyText
    source_excerpt: NonEmptyText | None = None


class PreferenceAssessment(DomainModel):
    checks: tuple[PreferenceCheck, ...] = ()
    summary: NonEmptyText

    @property
    def aligned_count(self) -> int:
        return sum(item.status == PreferenceStatus.ALIGNED for item in self.checks)

    @property
    def not_aligned_count(self) -> int:
        return sum(item.status == PreferenceStatus.NOT_ALIGNED for item in self.checks)

    @property
    def unknown_count(self) -> int:
        return sum(item.status == PreferenceStatus.UNKNOWN for item in self.checks)

    @property
    def has_checks(self) -> bool:
        return bool(self.checks)
