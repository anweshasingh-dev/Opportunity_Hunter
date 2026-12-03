"""Small deterministic rule vocabulary; unsupported source wording stays unresolved."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from opportunity_hunter.domain.models.criteria import (
    ComparisonOperator, CriterionKind, EligibilityCriterion,
)
from opportunity_hunter.domain.models.extraction import ExtractedOpportunity
from opportunity_hunter.domain.models.opportunity import DeadlineKind, OpportunityDeadline
from opportunity_hunter.domain.models.profile import FactValue, ProfileField

NORMALIZATION_VERSION = "1.0.0"
KINDS: dict[str, DeadlineKind] = {item.value.replace("_", " "): item for item in DeadlineKind}
MONTHS = {name: index for index, name in enumerate(
    ("january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"), start=1,
)}
KIND_PATTERN = "|".join(re.escape(name) for name in KINDS)
DEADLINE_PREFIX = rf"(?P<kind>{KIND_PATTERN})(?: deadline)?\s*:\s*"
ISO_DEADLINE = re.compile(
    DEADLINE_PREFIX + r"(?P<at>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2}))\.?",
    re.IGNORECASE,
)
ENGLISH_DEADLINE = re.compile(
    DEADLINE_PREFIX + r"(?P<day>\d{1,2}) (?P<month>[a-z]+) (?P<year>\d{4})"
    r"(?: at |, )(?P<hour>\d{2}):(?P<minute>\d{2}) "
    r"(?P<zone>UTC|GMT|India Standard Time|[+-]\d{2}:\d{2})\.?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedFields:
    criteria: tuple[EligibilityCriterion, ...]
    unresolved_requirements: tuple[str, ...]
    deadlines: tuple[OpportunityDeadline, ...]
    unresolved_deadlines: tuple[str, ...]
    rolling: bool
    open_to_all: bool


def _rule(quote: str) -> tuple[ProfileField, ComparisonOperator, FactValue] | None:
    text = " ".join(quote.split())
    match = re.fullmatch(
        r"(?:Requires?|Applicants must have) (Python|JavaScript|Java|SQL)(?: skills)?\.?",
        text, re.IGNORECASE,
    )
    if match:
        skill = {"python": "Python", "javascript": "JavaScript", "java": "Java", "sql": "SQL"}[
            match[1].lower()
        ]
        return ProfileField.SKILLS, ComparisonOperator.CONTAINS_ALL, (skill,)
    if re.fullmatch(r"Applicants must be (?:currently )?enrolled students\.?", text, re.IGNORECASE):
        return ProfileField.IS_STUDENT, ComparisonOperator.EQUALS, True
    match = re.fullmatch(
        r"Applicants must have at least (\d+) months of (?:work )?experience\.?",
        text, re.IGNORECASE,
    )
    if match:
        return ProfileField.EXPERIENCE_MONTHS, ComparisonOperator.GREATER_OR_EQUAL, int(match[1])
    match = re.fullmatch(r"Applicants must reside in (India|Canada|United States)\.?", text, re.IGNORECASE)
    if match:
        country = {"india": "India", "canada": "Canada", "united states": "United States"}[match[1].lower()]
        return ProfileField.COUNTRY, ComparisonOperator.EQUALS, country
    return None


def _deadline(quote: str, index: int) -> OpportunityDeadline | None:
    text = " ".join(quote.split())
    match = ISO_DEADLINE.fullmatch(text)
    try:
        if match:
            raw_at = match["at"]
            if raw_at[-1].lower() != "z" and (
                int(raw_at[-5:-3]) > 23 or int(raw_at[-2:]) > 59
            ):
                return None
            at = datetime.fromisoformat(raw_at.replace("Z", "+00:00").replace("z", "+00:00"))
        else:
            match = ENGLISH_DEADLINE.fullmatch(text)
            if not match:
                return None
            zone_name = match["zone"].lower()
            if zone_name in {"utc", "gmt"}:
                zone = timezone.utc
            elif zone_name == "india standard time":
                zone = timezone(timedelta(hours=5, minutes=30))
            else:
                sign = 1 if zone_name[0] == "+" else -1
                hours, minutes = int(zone_name[1:3]), int(zone_name[4:6])
                if hours > 23 or minutes > 59:
                    return None
                zone = timezone(sign * timedelta(hours=hours, minutes=minutes))
            at = datetime(
                int(match["year"]), MONTHS[match["month"].lower()], int(match["day"]),
                int(match["hour"]), int(match["minute"]), tzinfo=zone,
            )
        kind = KINDS[match["kind"].lower()]
        return OpportunityDeadline(id=f"deadline-{index}", label=quote, kind=kind, at=at)
    except (KeyError, ValueError):
        return None


def parse_deadline_quote(quote: str, index: int = 0) -> OpportunityDeadline | None:
    """Expose the same strict date vocabulary used by reviewed imports."""
    return _deadline(quote, index)


def is_rolling_quote(quote: str) -> bool:
    return bool(re.fullmatch(
        r"Applications are accepted on a rolling basis\.?", " ".join(quote.split()),
        re.IGNORECASE,
    ))


def normalize_quotes(
    requirements: Sequence[str], deadlines: Sequence[str], source_url: str,
) -> NormalizedFields:
    criteria: list[EligibilityCriterion] = []
    unresolved_rules: list[str] = []
    open_quotes: list[str] = []
    for index, quote in enumerate(requirements):
        text = " ".join(quote.split())
        if re.fullmatch(r"(?:Open to all applicants|Anyone may apply)\.?", text, re.IGNORECASE):
            open_quotes.append(quote)
            continue
        rule = _rule(quote)
        if rule is None:
            unresolved_rules.append(quote)
            continue
        field, operator, expected = rule
        criteria.append(EligibilityCriterion(
            id=f"requirement-{index}", label=quote, field=field, operator=operator,
            expected_value=expected, kind=CriterionKind.HARD,
            source_url=source_url, source_excerpt=quote,
        ))
    if open_quotes and (criteria or unresolved_rules):
        unresolved_rules.extend(open_quotes)
    parsed_deadlines: list[OpportunityDeadline] = []
    unresolved_dates: list[str] = []
    rolling_quotes: list[str] = []
    for index, quote in enumerate(deadlines):
        if is_rolling_quote(quote):
            rolling_quotes.append(quote)
            continue
        deadline = _deadline(quote, index)
        if deadline is None:
            unresolved_dates.append(quote)
        else:
            parsed_deadlines.append(deadline)
    conflicting = len({item.kind for item in parsed_deadlines}) != len(parsed_deadlines)
    if conflicting or (rolling_quotes and (parsed_deadlines or unresolved_dates)):
        unresolved_dates = list(deadlines)
    return NormalizedFields(
        criteria=tuple(criteria), unresolved_requirements=tuple(unresolved_rules),
        deadlines=tuple(parsed_deadlines), unresolved_deadlines=tuple(unresolved_dates),
        rolling=bool(rolling_quotes) and not parsed_deadlines and not unresolved_dates,
        open_to_all=bool(open_quotes) and not criteria and not unresolved_rules,
    )


def normalize_extraction(item: ExtractedOpportunity, source_url: str) -> NormalizedFields:
    return normalize_quotes(item.requirements, item.deadlines, source_url)
