"""Readable labels and list transforms, independent of Streamlit."""

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from opportunity_hunter.application.catalog import OpportunityMatch
from opportunity_hunter.domain.models.eligibility import CheckStatus, EligibilityStatus
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.domain.models.profile import FactValue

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


def format_datetime(value: datetime) -> str:
    return value.astimezone(ZoneInfo("Asia/Kolkata")).strftime("%d %b %Y, %H:%M IST")


def format_value(value: FactValue | None) -> str:
    if value is None:
        return "Not provided"
    if type(value) is bool:
        return "Yes" if value else "No"
    if isinstance(value, tuple):
        return ", ".join(value) or "None listed"
    return str(value)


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
        and (catalog_view != "imported" or match.opportunity.source_review is not None)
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
