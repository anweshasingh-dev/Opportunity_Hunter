"""Readable labels and list transforms, independent of Streamlit."""

from datetime import datetime, timezone
from enum import StrEnum
from zoneinfo import ZoneInfo
from opportunity_hunter.domain.services.timekeeping import utc_datetime, validate_timezone

from opportunity_hunter.application.catalog import OpportunityMatch
from opportunity_hunter.domain.models.eligibility import (
    AvailabilityStatus,
    CheckStatus,
    EligibilityStatus,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceKind
from opportunity_hunter.domain.models.profile import FactValue
from opportunity_hunter.domain.services.ranking import REVIEW_SOURCE_DAYS

CATEGORY_LABELS = {
    OpportunityType.SCHOLARSHIP: "Scholarships",
    OpportunityType.HACKATHON: "Hackathons",
    OpportunityType.INTERNSHIP: "Internships",
    OpportunityType.RESEARCH_CONFERENCE: "Research conferences",
    OpportunityType.LEARNING: "Learning opportunities",
    OpportunityType.JOB: "Jobs",
    OpportunityType.FELLOWSHIP: "Fellowships",
    OpportunityType.GRANT: "Grants",
    OpportunityType.COMPETITION: "Competitions",
}
ELIGIBILITY_LABELS = {
    EligibilityStatus.ELIGIBLE: "Eligible",
    EligibilityStatus.INELIGIBLE: "Not eligible",
    EligibilityStatus.UNKNOWN: "Need information",
    EligibilityStatus.AMBIGUOUS: "Review wording",
}
AVAILABILITY_LABELS = {
    "open": "Open", "closed": "Closed", "upcoming": "Upcoming",
    "rolling": "Rolling", "unknown": "Deadline unknown",
}
CHECK_LABELS = {
    CheckStatus.PASS: "Pass", CheckStatus.FAIL: "Does not meet",
    CheckStatus.UNKNOWN: "Need information", CheckStatus.AMBIGUOUS: "Review wording",
}


class RecommendationLane(StrEnum):
    ELIGIBLE_OPEN = "eligible_open"
    NEEDS_REVIEW = "needs_review"
    CLOSED_STALE = "closed_stale"
    INELIGIBLE = "ineligible"


RECOMMENDATION_LANE_ORDER = (
    RecommendationLane.ELIGIBLE_OPEN,
    RecommendationLane.NEEDS_REVIEW,
    RecommendationLane.CLOSED_STALE,
    RecommendationLane.INELIGIBLE,
)

RECOMMENDATION_LANE_LABELS = {
    RecommendationLane.ELIGIBLE_OPEN: "Eligible and open",
    RecommendationLane.NEEDS_REVIEW: "Needs review",
    RecommendationLane.CLOSED_STALE: "Closed or stale",
    RecommendationLane.INELIGIBLE: "Ineligible",
}

RECOMMENDATION_LANE_DESCRIPTIONS = {
    RecommendationLane.ELIGIBLE_OPEN: (
        "Primary recommendations that meet recorded requirements and are open or rolling."
    ),
    RecommendationLane.NEEDS_REVIEW: (
        "Eligibility or availability needs attention, including unknown, ambiguous or upcoming records."
    ),
    RecommendationLane.CLOSED_STALE: (
        "The deadline has passed or the source snapshot is more than 30 days old."
    ),
    RecommendationLane.INELIGIBLE: "A recorded hard requirement is not met.",
}


def format_datetime(value: datetime, timezone_name: str = "Asia/Kolkata") -> str:
    local = utc_datetime(value).astimezone(ZoneInfo(validate_timezone(timezone_name)))
    offset = local.strftime("%z")
    return local.strftime("%d %b %Y, %H:%M %Z") + f" (UTC{offset[:3]}:{offset[3:]})"


def format_value(value: FactValue | None) -> str:
    if value is None:
        return "Not provided"
    if type(value) is bool:
        return "Yes" if value else "No"
    if isinstance(value, tuple):
        return ", ".join(value) or "None listed"
    return str(value)


def recommendation_lane(match: OpportunityMatch, *, as_of: datetime) -> RecommendationLane:
    """Place a match in one action-oriented lane without hiding hard failures."""
    status = match.evaluation.status
    availability = match.evaluation.availability
    source_age = as_of - match.opportunity.source.retrieved_at

    if status == EligibilityStatus.INELIGIBLE:
        return RecommendationLane.INELIGIBLE
    if (
        availability == AvailabilityStatus.CLOSED
        or source_age.days > REVIEW_SOURCE_DAYS
    ):
        return RecommendationLane.CLOSED_STALE
    if (
        status == EligibilityStatus.ELIGIBLE
        and availability in {AvailabilityStatus.OPEN, AvailabilityStatus.ROLLING}
        and source_age.total_seconds() >= 0
    ):
        return RecommendationLane.ELIGIBLE_OPEN
    return RecommendationLane.NEEDS_REVIEW


def group_recommendation_lanes(
    matches: tuple[OpportunityMatch, ...], *, as_of: datetime,
) -> dict[RecommendationLane, tuple[OpportunityMatch, ...]]:
    """Preserve the current result order within each recommendation lane."""
    grouped: dict[RecommendationLane, list[OpportunityMatch]] = {
        lane: [] for lane in RECOMMENDATION_LANE_ORDER
    }
    for match in matches:
        grouped[recommendation_lane(match, as_of=as_of)].append(match)
    return {lane: tuple(grouped[lane]) for lane in RECOMMENDATION_LANE_ORDER}


def filter_matches(
    matches: tuple[OpportunityMatch, ...], *, query: str = "",
    categories: tuple[str, ...] = (), eligibility: str = "all",
    availability: str = "all", saved_only: bool = False, sort: str = "title",
    catalog_view: str = "all",
) -> tuple[OpportunityMatch, ...]:
    needle = query.strip().casefold()
    results = [
        match for match in matches
        if (not saved_only or match.saved)
        and (catalog_view != "saved" or match.saved)
        and (
            catalog_view != "imported"
            or match.opportunity.source_review is not None
            or match.opportunity.source.kind == SourceKind.EMAIL
        )
        and (catalog_view != "synthetic" or match.opportunity.is_synthetic)
        and (not categories or match.opportunity.category.value in categories)
        and (eligibility == "all" or match.evaluation.status.value == eligibility)
        and (availability == "all" or match.evaluation.availability.value == availability)
        and (not needle or needle in " ".join((
            match.opportunity.title, match.opportunity.provider, match.opportunity.description,
            CATEGORY_LABELS[match.opportunity.category], " ".join(match.opportunity.tags),
        )).casefold())
    ]
    if sort == "fit":
        results.sort(key=lambda item: (
            item.fit is None,
            -(item.fit.total if item.fit else 0),
            item.opportunity.title.casefold(),
        ))
    elif sort == "eligibility":
        order = {"eligible": 0, "unknown": 1, "ambiguous": 2, "ineligible": 3}
        results.sort(key=lambda item: (
            order[item.evaluation.status.value],
            item.evaluation.availability.value not in {"open", "rolling"},
            item.opportunity.title.casefold(),
        ))
    elif sort == "deadline":
        results.sort(key=lambda item: (
            item.opportunity.primary_deadline.at if item.opportunity.primary_deadline
            else datetime.max.replace(tzinfo=timezone.utc), item.opportunity.title.casefold(),
        ))
    else:
        results.sort(key=lambda item: item.opportunity.title.casefold())
    return tuple(results)
