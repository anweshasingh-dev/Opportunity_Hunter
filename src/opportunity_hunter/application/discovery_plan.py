"""Inspectably build queries from selected categories and verified profile keywords."""

import re
from datetime import datetime
from urllib.parse import urlsplit

from opportunity_hunter.domain.models.discovery import SearchQuery, DISCOVERY_CATEGORIES
from opportunity_hunter.domain.services.ranking import GOAL_ALIASES
from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.domain.models.profile import ProfileField, UserProfile, VerificationState

CATEGORY_TERMS = {
    OpportunityType.INTERNSHIP: "internship student programme application",
    OpportunityType.JOB: "graduate job career application",
    OpportunityType.RESEARCH_CONFERENCE: "research conference call for papers",
    OpportunityType.LEARNING: "learning course training",
}


def plan_queries(
    profile: UserProfile, categories: tuple[OpportunityType, ...], *,
    source_urls: dict[OpportunityType, tuple[str, ...]], as_of: datetime,
) -> tuple[SearchQuery, ...]:
    aware_datetime(as_of)
    result = []
    for category in categories:
        fields = (
            (ProfileField.RESEARCH_AREAS, ProfileField.INTERESTS)
            if category == OpportunityType.RESEARCH_CONFERENCE else
            (ProfileField.SKILLS, ProfileField.INTERESTS)
        )
        terms: list[str] = []
        for field in fields:
            fact = profile.fact_for(field)
            if (
                fact is None or fact.verification != VerificationState.VERIFIED
                or fact.verified_at is None or fact.verified_at > as_of
                or not isinstance(fact.value, tuple)
            ):
                continue
            for value in fact.value:
                if re.fullmatch(r"[A-Za-z][A-Za-z0-9 +.#-]{0,31}", value) and value not in terms:
                    terms.append(value)
        hosts = tuple(dict.fromkeys(
            urlsplit(url).hostname or "" for url in source_urls.get(category, ())
        ))
        result.append(SearchQuery(
            category=category, text=" ".join([CATEGORY_TERMS[category], *terms[:2]]), domains=hosts,
        ))
    return tuple(result)

def default_categories(profile: UserProfile) -> list[str]:
    goals = {goal.strip().casefold().replace("_", " ") for goal in profile.goals}
    selected = [category.value for category in DISCOVERY_CATEGORIES if goals & GOAL_ALIASES[category]]
    return selected[:2] or ["learning"]
