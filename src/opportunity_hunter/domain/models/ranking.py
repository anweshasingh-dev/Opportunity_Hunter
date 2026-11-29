"""Transparent fit scores for opportunities that have no hard-rule failure."""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from opportunity_hunter.domain.models.common import DomainModel, NonEmptyText


class FitComponent(StrEnum):
    GOAL_ALIGNMENT = "goal_alignment"
    SKILL_ALIGNMENT = "skill_alignment"
    ELIGIBILITY_CONFIDENCE = "eligibility_confidence"
    DEADLINE_READINESS = "deadline_readiness"
    EFFORT_FIT = "effort_fit"
    SOURCE_FRESHNESS = "source_freshness"


COMPONENT_WEIGHTS = {
    FitComponent.GOAL_ALIGNMENT: 25,
    FitComponent.SKILL_ALIGNMENT: 20,
    FitComponent.ELIGIBILITY_CONFIDENCE: 25,
    FitComponent.DEADLINE_READINESS: 15,
    FitComponent.EFFORT_FIT: 10,
    FitComponent.SOURCE_FRESHNESS: 5,
}


class FitScoreComponent(DomainModel):
    component: FitComponent
    score: int = Field(ge=0, strict=True)
    weight: int = Field(gt=0, strict=True)
    reason: NonEmptyText

    @model_validator(mode="after")
    def validate_weight(self) -> Self:
        expected = COMPONENT_WEIGHTS[self.component]
        if self.weight != expected:
            raise ValueError(f"{self.component.value} must use weight {expected}")
        if self.score > self.weight:
            raise ValueError("component score cannot exceed its weight")
        return self


class FitScore(DomainModel):
    rule_version: NonEmptyText
    total: int = Field(ge=0, le=100, strict=True)
    components: tuple[FitScoreComponent, ...]
    summary: NonEmptyText

    @model_validator(mode="after")
    def validate_breakdown(self) -> Self:
        keys = tuple(item.component for item in self.components)
        if len(keys) != len(set(keys)):
            raise ValueError("fit score components must be unique")
        if set(keys) != set(COMPONENT_WEIGHTS):
            raise ValueError("fit score must include every documented component")
        if self.total != sum(item.score for item in self.components):
            raise ValueError("fit score total must equal its component scores")
        return self
