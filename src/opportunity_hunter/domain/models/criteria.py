"""Structured eligibility requirements with source evidence."""

from enum import StrEnum
from typing import Self

from pydantic import field_validator, model_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, canonical_url
from opportunity_hunter.domain.models.profile import (
    LIST_FIELDS,
    NUMBER_FIELDS,
    TEXT_FIELDS,
    FactValue,
    ProfileField,
    validate_fact_value,
)


class CriterionKind(StrEnum):
    HARD = "hard"
    SOFT = "soft"


class ComparisonOperator(StrEnum):
    EQUALS = "equals"
    NOT_EQUALS = "not_equals"
    IN = "in"
    NOT_IN = "not_in"
    GREATER_THAN = "greater_than"
    GREATER_OR_EQUAL = "greater_or_equal"
    LESS_THAN = "less_than"
    LESS_OR_EQUAL = "less_or_equal"
    CONTAINS_ANY = "contains_any"
    CONTAINS_ALL = "contains_all"


NUMERIC_OPERATORS = frozenset(
    {ComparisonOperator.GREATER_THAN, ComparisonOperator.GREATER_OR_EQUAL,
     ComparisonOperator.LESS_THAN, ComparisonOperator.LESS_OR_EQUAL}
)
COLLECTION_OPERATORS = frozenset(
    {ComparisonOperator.CONTAINS_ANY, ComparisonOperator.CONTAINS_ALL}
)
MEMBERSHIP_OPERATORS = frozenset({ComparisonOperator.IN, ComparisonOperator.NOT_IN})


class EligibilityCriterion(DomainModel):
    id: Identifier
    label: NonEmptyText
    field: ProfileField
    operator: ComparisonOperator
    expected_value: FactValue | None = None
    kind: CriterionKind = CriterionKind.HARD
    source_url: NonEmptyText
    source_excerpt: NonEmptyText
    ambiguity_reason: NonEmptyText | None = None

    _validate_url = field_validator("source_url")(canonical_url)

    @model_validator(mode="after")
    def validate_comparison(self) -> Self:
        if self.ambiguity_reason:
            return self
        expected = self.expected_value
        if expected is None:
            raise ValueError("a clear criterion requires expected_value")
        if self.operator in NUMERIC_OPERATORS:
            if self.field not in NUMBER_FIELDS:
                raise ValueError("numeric comparisons require a numeric profile field")
            validate_fact_value(self.field, expected)
        elif self.operator in MEMBERSHIP_OPERATORS:
            if self.field not in TEXT_FIELDS:
                raise ValueError("in/not_in require a text field")
            if not isinstance(expected, tuple) or not expected or any(not v.strip() for v in expected):
                raise ValueError("membership comparisons require a non-empty list of text")
        elif self.operator in COLLECTION_OPERATORS:
            if self.field not in LIST_FIELDS:
                raise ValueError("contains_any/contains_all require a list field")
            validate_fact_value(self.field, expected)
            if not expected:
                raise ValueError("collection comparisons require at least one value")
        else:
            validate_fact_value(self.field, expected)
        return self
