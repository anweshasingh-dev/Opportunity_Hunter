"""Evidence-backed application drafts and provider-neutral selection schemas."""

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import Field, StrictBool, field_validator, model_validator

from opportunity_hunter.domain.models.common import (
    DomainModel,
    Identifier,
    NonEmptyText,
    aware_datetime,
)
from opportunity_hunter.domain.models.profile import EvidenceType, FactValue, ProfileField


class DraftStatus(StrEnum):
    DRAFT = "draft"
    APPROVED = "approved"


class DraftFact(DomainModel):
    id: Identifier
    field: ProfileField
    value: FactValue
    evidence_type: EvidenceType
    evidence_ref: NonEmptyText


class DraftRequirement(DomainModel):
    id: Identifier
    label: NonEmptyText
    source_excerpt: NonEmptyText | None = None
    profile_field: ProfileField | None = None


class DraftRequest(DomainModel):
    workspace_id: Identifier
    profile_id: Identifier
    profile_version: int = Field(ge=1, strict=True)
    opportunity_id: Identifier
    opportunity_title: NonEmptyText
    snapshot_id: Identifier
    facts: tuple[DraftFact, ...]
    requirements: tuple[DraftRequirement, ...]

    @model_validator(mode="after")
    def validate_ids(self) -> Self:
        if len({item.id for item in self.facts}) != len(self.facts):
            raise ValueError("draft fact IDs must be unique")
        if len({item.id for item in self.requirements}) != len(self.requirements):
            raise ValueError("draft requirement IDs must be unique")
        if not self.requirements:
            raise ValueError("drafting requires at least one application requirement")
        return self


class DraftSelection(DomainModel):
    requirement_id: Identifier
    fact_ids: tuple[Identifier, ...]

    @model_validator(mode="after")
    def validate_unique_fact_ids(self) -> Self:
        if len(set(self.fact_ids)) != len(self.fact_ids):
            raise ValueError("draft selection fact IDs must be unique")
        return self


class DraftProposal(DomainModel):
    provider: Identifier
    model: Identifier
    prompt_version: Identifier
    selections: tuple[DraftSelection, ...]
    note: NonEmptyText | None = None


class DraftSection(DomainModel):
    id: Identifier
    heading: NonEmptyText
    text: NonEmptyText
    fact_ids: tuple[Identifier, ...]
    requirement_ids: tuple[Identifier, ...]
    supported: StrictBool
    warning: NonEmptyText | None = None
    user_edited: StrictBool = False

    @model_validator(mode="after")
    def validate_support(self) -> Self:
        if len(set(self.fact_ids)) != len(self.fact_ids):
            raise ValueError("draft section fact IDs must be unique")
        if len(set(self.requirement_ids)) != len(self.requirement_ids):
            raise ValueError("draft section requirement IDs must be unique")
        if self.supported and (not self.fact_ids or self.warning is not None):
            raise ValueError("supported draft sections require citations and no warning")
        if not self.supported and self.warning is None:
            raise ValueError("unsupported draft sections require a warning")
        return self


class ApplicationDraft(DomainModel):
    id: Identifier
    workspace_id: Identifier
    profile_id: Identifier
    profile_version: int = Field(ge=1, strict=True)
    opportunity_id: Identifier
    snapshot_id: Identifier
    revision: int = Field(ge=1, strict=True)
    status: DraftStatus = DraftStatus.DRAFT
    provider: Identifier
    model: Identifier
    prompt_version: Identifier
    note: NonEmptyText | None = None
    created_at: datetime
    approved_at: datetime | None = None
    sections: tuple[DraftSection, ...]

    @field_validator("created_at", "approved_at")
    @classmethod
    def validate_timestamps(cls, value: datetime | None) -> datetime | None:
        return aware_datetime(value) if value is not None else None

    @model_validator(mode="after")
    def validate_draft(self) -> Self:
        if not self.sections:
            raise ValueError("an application draft requires at least one section")
        if len({item.id for item in self.sections}) != len(self.sections):
            raise ValueError("draft section IDs must be unique")
        if self.status == DraftStatus.APPROVED:
            if self.approved_at is None or any(not item.supported for item in self.sections):
                raise ValueError("only a fully supported draft can be approved")
        elif self.approved_at is not None:
            raise ValueError("unapproved drafts cannot have approved_at")
        return self

    @property
    def is_fully_supported(self) -> bool:
        return all(item.supported for item in self.sections)
