"""A common opportunity model with category-specific deadlines."""

from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from typing import Self

from pydantic import StrictBool, field_validator, model_validator

from opportunity_hunter.domain.models.common import (
    DomainModel, Identifier, NonEmptyText, aware_datetime, canonical_url,
)
from opportunity_hunter.domain.models.criteria import EligibilityCriterion
from opportunity_hunter.domain.models.review import SourceReview


class SourceKind(StrEnum):
    OFFICIAL_PAGE = "official_page"
    EMAIL = "email"


class CommunicationLoad(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    UNSPECIFIED = "unspecified"


class OpportunityType(StrEnum):
    SCHOLARSHIP = "scholarship"
    HACKATHON = "hackathon"
    INTERNSHIP = "internship"
    RESEARCH_CONFERENCE = "research_conference"
    LEARNING = "learning"
    JOB = "job"
    FELLOWSHIP = "fellowship"
    GRANT = "grant"
    COMPETITION = "competition"


class ParticipationMode(StrEnum):
    REMOTE = "remote"
    ONSITE = "onsite"
    HYBRID = "hybrid"
    UNSPECIFIED = "unspecified"


class DeadlineKind(StrEnum):
    APPLICATION = "application"
    PAPER_SUBMISSION = "paper_submission"
    ABSTRACT_SUBMISSION = "abstract_submission"
    REGISTRATION = "registration"
    ENROLLMENT = "enrollment"
    CHALLENGE_SUBMISSION = "challenge_submission"


class DeadlinePolicy(StrEnum):
    FIXED = "fixed"
    ROLLING = "rolling"
    UNSPECIFIED = "unspecified"


class SourceSnapshot(DomainModel):
    id: Identifier
    url: NonEmptyText
    retrieved_at: datetime
    text: NonEmptyText
    kind: SourceKind = SourceKind.OFFICIAL_PAGE
    label: NonEmptyText | None = None

    _validate_url = field_validator("url")(canonical_url)
    _validate_timestamp = field_validator("retrieved_at")(aware_datetime)

    @property
    def content_hash(self) -> str:
        return sha256(self.text.encode("utf-8")).hexdigest()


class OpportunityDeadline(DomainModel):
    id: Identifier
    label: NonEmptyText
    kind: DeadlineKind
    at: datetime

    _validate_timestamp = field_validator("at")(aware_datetime)


class Opportunity(DomainModel):
    id: Identifier
    title: NonEmptyText
    category: OpportunityType
    provider: NonEmptyText
    description: NonEmptyText
    is_synthetic: StrictBool
    source: SourceSnapshot
    verified_official_source: SourceSnapshot | None = None
    criteria: tuple[EligibilityCriterion, ...] = ()
    eligibility_open_to_all: StrictBool = False
    unresolved_requirements: tuple[NonEmptyText, ...] = ()
    unresolved_deadlines: tuple[NonEmptyText, ...] = ()
    source_review: SourceReview | None = None
    participation_mode: ParticipationMode = ParticipationMode.UNSPECIFIED
    communication_load: CommunicationLoad = CommunicationLoad.UNSPECIFIED
    location: NonEmptyText | None = None
    tags: tuple[NonEmptyText, ...] = ()
    deadline_policy: DeadlinePolicy = DeadlinePolicy.UNSPECIFIED
    deadlines: tuple[OpportunityDeadline, ...] = ()
    primary_deadline_id: Identifier | None = None
    opens_at: datetime | None = None
    event_starts_at: datetime | None = None
    event_ends_at: datetime | None = None
    import_note: NonEmptyText | None = None

    @field_validator("opens_at", "event_starts_at", "event_ends_at")
    @classmethod
    def validate_timestamp(cls, value: datetime | None) -> datetime | None:
        return aware_datetime(value) if value is not None else None

    @model_validator(mode="after")
    def validate_relationships(self) -> Self:
        if self.unresolved_deadlines and self.deadline_policy != DeadlinePolicy.UNSPECIFIED:
            raise ValueError("unresolved deadline wording must keep application availability unknown")
        if self.is_synthetic and self.source_review is not None:
            raise ValueError("a reviewed live source cannot be marked synthetic")
        if len({item.id for item in self.criteria}) != len(self.criteria):
            raise ValueError("criterion IDs must be unique within an opportunity")
        if len({item.id for item in self.deadlines}) != len(self.deadlines):
            raise ValueError("deadline IDs must be unique")
        if self.deadline_policy == DeadlinePolicy.FIXED:
            if self.primary_deadline is None:
                raise ValueError("fixed deadlines require a valid primary_deadline_id")
        elif self.primary_deadline_id is not None:
            raise ValueError("only fixed deadlines may have primary_deadline_id")
        if self.opens_at and self.primary_deadline and self.opens_at >= self.primary_deadline.at:
            raise ValueError("opens_at must precede the primary deadline")
        if self.event_starts_at and self.event_ends_at and self.event_ends_at < self.event_starts_at:
            raise ValueError("event_ends_at must not precede event_starts_at")
        if self.eligibility_open_to_all and (
            self.unresolved_requirements or any(item.kind == "hard" for item in self.criteria)
        ):
            raise ValueError("open-to-all opportunities cannot contain hard restrictions")
        return self

    @property
    def primary_deadline(self) -> OpportunityDeadline | None:
        return next((item for item in self.deadlines if item.id == self.primary_deadline_id), None)
