"""Typed requests, search links and persisted unreviewed discovery candidates."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import Field, field_validator, model_validator

from opportunity_hunter.domain.models.common import DomainModel, Identifier, NonEmptyText, aware_datetime
from opportunity_hunter.domain.models.extraction import LivePreview
from opportunity_hunter.domain.models.opportunity import OpportunityType

DISCOVERY_CATEGORIES = (
    OpportunityType.INTERNSHIP, OpportunityType.JOB,
    OpportunityType.RESEARCH_CONFERENCE, OpportunityType.LEARNING,
)


class DiscoveryLimits(DomainModel):
    max_pages: int = Field(default=3, ge=1, le=4)
    max_search_calls: int = Field(default=4, ge=0, le=4)
    max_results_per_query: int = Field(default=6, ge=1, le=6)
    max_seconds: float = Field(default=90.0, ge=10, le=120)
    max_cost_usd: float = Field(default=0.03, gt=0, le=0.12)


class DiscoveryRequest(DomainModel):
    categories: Annotated[tuple[OpportunityType, ...], Field(min_length=1, max_length=4)]
    mode: str = Field(default="approved_sources", pattern="^(approved_sources|web_search)$")
    refresh_known: bool = False
    limits: DiscoveryLimits = DiscoveryLimits()

    @model_validator(mode="after")
    def validate_categories(self) -> Self:
        if len(set(self.categories)) != len(self.categories):
            raise ValueError("choose each category once")
        if any(item not in DISCOVERY_CATEGORIES for item in self.categories):
            raise ValueError("choose a supported live-discovery category")
        return self


class SearchQuery(DomainModel):
    category: OpportunityType
    text: Annotated[str, Field(min_length=1, max_length=400)]
    domains: tuple[NonEmptyText, ...]


class SearchHit(DomainModel):
    url: NonEmptyText
    title: str = Field(default="", max_length=400)
    description: str = Field(default="", max_length=1200)


class DiscoveryCandidate(DomainModel):
    id: Identifier
    run_id: Identifier
    query_category: OpportunityType
    preview: LivePreview
    created_at: datetime
    status: str = Field(default="pending", pattern="^(pending|imported|dismissed)$")

    _validate_time = field_validator("created_at")(aware_datetime)
