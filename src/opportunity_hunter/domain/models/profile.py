"""General applicant profiles for students, researchers and professionals."""

from datetime import datetime
from enum import StrEnum
from typing import Self

from pydantic import Field, StrictBool, StrictFloat, StrictInt, StrictStr, field_validator, model_validator

from opportunity_hunter.domain.models.common import (
    DomainModel,
    Identifier,
    NonEmptyText,
    aware_datetime,
)

FactValue = StrictStr | StrictInt | StrictFloat | StrictBool | tuple[StrictStr, ...]


class ProfileField(StrEnum):
    COUNTRY = "country"
    EDUCATION_LEVEL = "education_level"
    FIELD_OF_STUDY = "field_of_study"
    GRADUATION_YEAR = "graduation_year"
    MARKS_PERCENTAGE = "marks_percentage"
    SKILLS = "skills"
    INTERESTS = "interests"
    RESEARCH_AREAS = "research_areas"
    EXPERIENCE_MONTHS = "experience_months"
    WORK_AUTHORIZATION_COUNTRIES = "work_authorization_countries"
    ANNUAL_INCOME = "annual_income"
    IS_STUDENT = "is_student"
    HOURS_PER_WEEK = "hours_per_week"


LIST_FIELDS = frozenset(
    {ProfileField.SKILLS, ProfileField.INTERESTS, ProfileField.RESEARCH_AREAS,
     ProfileField.WORK_AUTHORIZATION_COUNTRIES}
)
NUMBER_FIELDS = frozenset(
    {ProfileField.GRADUATION_YEAR, ProfileField.MARKS_PERCENTAGE,
     ProfileField.EXPERIENCE_MONTHS, ProfileField.ANNUAL_INCOME, ProfileField.HOURS_PER_WEEK}
)
TEXT_FIELDS = frozenset(
    {ProfileField.COUNTRY, ProfileField.EDUCATION_LEVEL, ProfileField.FIELD_OF_STUDY}
)


def validate_fact_value(field: ProfileField, value: FactValue) -> FactValue:
    """Do not coerce numeric strings or booleans into applicant qualifications."""
    if field in TEXT_FIELDS:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field.value} requires non-empty text")
    elif field in LIST_FIELDS:
        if not isinstance(value, tuple) or any(not item.strip() for item in value):
            raise ValueError(f"{field.value} requires a list of non-empty strings")
    elif field == ProfileField.IS_STUDENT:
        if type(value) is not bool:
            raise ValueError("is_student requires a boolean")
    elif field in NUMBER_FIELDS:
        if type(value) not in {int, float}:
            raise ValueError(f"{field.value} requires a number, not a boolean or text")
        assert isinstance(value, (int, float))
        if value < 0:
            raise ValueError(f"{field.value} cannot be negative")
        if field == ProfileField.MARKS_PERCENTAGE and value > 100:
            raise ValueError("marks_percentage must be between 0 and 100")
        if field == ProfileField.HOURS_PER_WEEK and value > 168:
            raise ValueError("hours_per_week cannot exceed 168")
        if field == ProfileField.GRADUATION_YEAR:
            if type(value) is not int or not 1900 <= value <= 2200:
                raise ValueError("graduation_year must be an integer from 1900 to 2200")
        if field == ProfileField.EXPERIENCE_MONTHS and type(value) is not int:
            raise ValueError("experience_months must be an integer")
    return value


class EvidenceType(StrEnum):
    SYNTHETIC = "synthetic"
    USER_CONFIRMATION = "user_confirmation"
    DOCUMENT = "document"


class VerificationState(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"


class ProfileFact(DomainModel):
    id: Identifier
    field: ProfileField
    value: FactValue
    evidence_type: EvidenceType
    evidence_ref: NonEmptyText
    evidence_quote: NonEmptyText | None = None
    evidence_page: int | None = Field(default=None, ge=1)
    evidence_file: NonEmptyText | None = None
    verification: VerificationState = VerificationState.UNVERIFIED
    verified_at: datetime | None = None

    @field_validator("verified_at")
    @classmethod
    def validate_timestamp(cls, value: datetime | None) -> datetime | None:
        return aware_datetime(value) if value is not None else None

    @model_validator(mode="after")
    def validate_evidence(self) -> Self:
        validate_fact_value(self.field, self.value)
        evidence = (self.evidence_quote, self.evidence_page, self.evidence_file)
        if any(item is not None for item in evidence):
            if self.evidence_type != EvidenceType.DOCUMENT or any(item is None for item in evidence):
                raise ValueError("document quote, page and filename must be stored together")
        if self.verification == VerificationState.VERIFIED and self.verified_at is None:
            raise ValueError("verified facts require verified_at")
        if self.verification == VerificationState.UNVERIFIED and self.verified_at is not None:
            raise ValueError("unverified facts cannot have verified_at")
        return self


class UserProfile(DomainModel):
    id: Identifier
    display_name: NonEmptyText
    version: int = Field(default=1, ge=1, strict=True)
    is_synthetic: StrictBool
    goals: tuple[NonEmptyText, ...] = ()
    facts: tuple[ProfileFact, ...] = ()

    @model_validator(mode="after")
    def validate_unique_facts(self) -> Self:
        if len({fact.id for fact in self.facts}) != len(self.facts):
            raise ValueError("profile fact IDs must be unique")
        if len({fact.field for fact in self.facts}) != len(self.facts):
            raise ValueError("each profile field may have only one fact")
        if not self.is_synthetic and any(
            fact.evidence_type == EvidenceType.SYNTHETIC for fact in self.facts
        ):
            raise ValueError("synthetic evidence requires a synthetic profile")
        return self

    def fact_for(self, field: ProfileField) -> ProfileFact | None:
        return next((fact for fact in self.facts if fact.field == field), None)
