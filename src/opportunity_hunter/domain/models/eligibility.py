"""Explainable eligibility results, independent of application availability."""

from datetime import datetime
from enum import StrEnum

from pydantic import Field, field_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime
from opportunity_hunter.domain.models.criteria import CriterionKind
from opportunity_hunter.domain.models.profile import FactValue, ProfileField


class EligibilityStatus(StrEnum):
    ELIGIBLE = "eligible"
    INELIGIBLE = "ineligible"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"


class CheckStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    AMBIGUOUS = "ambiguous"


class AvailabilityStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    UPCOMING = "upcoming"
    ROLLING = "rolling"
    UNKNOWN = "unknown"


class CriterionResult(DomainModel):
    criterion_id: Identifier
    kind: CriterionKind
    field: ProfileField
    status: CheckStatus
    reason: NonEmptyText
    source_url: NonEmptyText
    source_excerpt: NonEmptyText
    actual_value: FactValue | None = None
    expected_value: FactValue | None = None
    profile_fact_id: Identifier | None = None
    profile_evidence_ref: NonEmptyText | None = None


class EligibilityEvaluation(DomainModel):
    id: Identifier
    profile_id: Identifier
    profile_version: int = Field(ge=1, strict=True)
    opportunity_id: Identifier
    snapshot_id: Identifier
    rule_version: NonEmptyText
    evaluated_at: datetime
    status: EligibilityStatus
    availability: AvailabilityStatus
    results: tuple[CriterionResult, ...]
    summary: NonEmptyText

    _validate_timestamp = field_validator("evaluated_at")(aware_datetime)
