"""Conservative parsing and preference-to-opportunity comparison.

Preferences never change eligibility. Unknown opportunity attributes stay
Unknown instead of becoming assumptions.
"""

import re

from opportunity_hunter.domain.models.criteria import ComparisonOperator
from opportunity_hunter.domain.models.opportunity import (
    CommunicationLoad,
    Opportunity,
    OpportunityType,
    ParticipationMode,
)
from opportunity_hunter.domain.models.preferences import (
    PreferenceAssessment,
    PreferenceCheck,
    PreferenceDraft,
    PreferenceStatus,
    UserPreferences,
    WorkModePreference,
)
from opportunity_hunter.domain.models.profile import ProfileField

CATEGORY_TERMS = {
    OpportunityType.JOB: r"\bjobs?\b",
    OpportunityType.INTERNSHIP: r"\binternships?\b",
    OpportunityType.SCHOLARSHIP: r"\bscholarships?\b",
    OpportunityType.HACKATHON: r"\bhackathons?\b",
    OpportunityType.RESEARCH_CONFERENCE: r"\b(?:research\s+)?conferences?\b",
    OpportunityType.LEARNING: r"\b(?:courses?|learning)\b",
    OpportunityType.FELLOWSHIP: r"\bfellowships?\b",
    OpportunityType.GRANT: r"\bgrants?\b",
    OpportunityType.COMPETITION: r"\bcompetitions?\b",
}

MODE_LABELS = {
    WorkModePreference.REMOTE: "Remote",
    WorkModePreference.ONSITE: "Onsite",
    WorkModePreference.HYBRID: "Hybrid",
    WorkModePreference.NO_PREFERENCE: "No preference",
    WorkModePreference.UNKNOWN: "Not stated",
}
LOAD_LABELS = {
    CommunicationLoad.LOW: "Low",
    CommunicationLoad.MEDIUM: "Medium",
    CommunicationLoad.HIGH: "High",
    CommunicationLoad.UNSPECIFIED: "Not stated",
}
CATEGORY_LABELS = {
    OpportunityType.SCHOLARSHIP: "scholarship",
    OpportunityType.HACKATHON: "hackathon",
    OpportunityType.INTERNSHIP: "internship",
    OpportunityType.RESEARCH_CONFERENCE: "research conference",
    OpportunityType.LEARNING: "learning opportunity",
    OpportunityType.JOB: "job",
    OpportunityType.FELLOWSHIP: "fellowship",
    OpportunityType.GRANT: "grant",
    OpportunityType.COMPETITION: "competition",
}


class PreferenceParser:
    """Turn special notes into an editable draft without inventing omissions."""

    def parse(self, raw_notes: str) -> PreferenceDraft:
        text = " ".join(raw_notes.split())
        if not text:
            raise ValueError("Add at least one special note before interpreting it.")
        lowered = text.casefold().replace("–", "-").replace("—", "-")
        notes: list[str] = []

        priorities: list[OpportunityType] = []
        first_match = re.search(r"(?i)\b(jobs?|internships?|scholarships?)\s+first\b", lowered)
        if first_match:
            priorities.append(_category_for_term(first_match.group(1)))
            notes.append(f"First category: {CATEGORY_LABELS[priorities[0]]}.")
        before_match = re.search(
            r"(?i)\b(jobs?|internships?)\s+(?:before|over)\s+(jobs?|internships?)\b", lowered
        )
        if before_match:
            for term in (before_match.group(1), before_match.group(2)):
                category = _category_for_term(term)
                if category not in priorities:
                    priorities.append(category)
            notes.append("Category order read from the note.")
        prefer_match = re.search(
            r"(?i)\bprefer(?:red)?\s+(jobs?|internships?|scholarships?|fellowships?)\b",
            lowered,
        )
        if prefer_match:
            category = _category_for_term(prefer_match.group(1))
            if category not in priorities:
                priorities.append(category)
            notes.append(f"Preferred category: {CATEGORY_LABELS[category]}.")

        work_mode = WorkModePreference.UNKNOWN
        modes_found = {
            mode for mode, pattern in (
                (WorkModePreference.REMOTE, r"\bremote\b|\bwork from home\b"),
                (WorkModePreference.ONSITE, r"\bon-?site\b|\bin person\b|\bin-person\b"),
                (WorkModePreference.HYBRID, r"\bhybrid\b"),
                (WorkModePreference.NO_PREFERENCE, r"\bno (?:work mode |location )?preference\b"),
            )
            if re.search(pattern, lowered)
        }
        if len(modes_found) == 1:
            work_mode = next(iter(modes_found))
            notes.append(f"Work mode: {MODE_LABELS[work_mode]}.")
        elif len(modes_found) > 1:
            notes.append("Several work modes were mentioned, so this stays Unknown for your review.")

        minimum: int | None = None
        maximum: int | None = None
        range_match = re.search(
            r"(?i)\b(\d{1,3})\s*-\s*(\d{1,3})\s*(?:hours?|hrs?)\s*(?:per|/|a)\s*week\b",
            lowered,
        )
        if range_match:
            first, second = int(range_match.group(1)), int(range_match.group(2))
            minimum, maximum = sorted((first, second))
            notes.append(f"Weekly hours read as {minimum}-{maximum}.")
        else:
            at_most = re.search(
                r"(?i)\b(?:at most|up to|max(?:imum)?)\s+(\d{1,3})\s*(?:hours?|hrs?)\s*(?:per|/|a)\s*week\b",
                lowered,
            )
            at_least = re.search(
                r"(?i)\b(?:at least|min(?:imum)?)\s+(\d{1,3})\s*(?:hours?|hrs?)\s*(?:per|/|a)\s*week\b",
                lowered,
            )
            single = re.search(
                r"(?i)\b(\d{1,3})\s*(?:hours?|hrs?)\s*(?:per|/|a)\s*week\b", lowered
            )
            if at_most:
                maximum = int(at_most.group(1))
                notes.append(f"Weekly maximum read as {maximum} hours.")
            elif at_least:
                minimum = int(at_least.group(1))
                notes.append(f"Weekly minimum read as {minimum} hours.")
            elif single:
                maximum = int(single.group(1))
                notes.append(f"Weekly hours read as about {maximum}.")
        if maximum is not None and not 1 <= maximum <= 168:
            maximum = None
            notes.append("Weekly hours were outside 1-168 and were not used.")
        if minimum is not None and not 1 <= minimum <= 168:
            minimum = None
            notes.append("Weekly hours were outside 1-168 and were not used.")
        if minimum is not None and maximum is not None and minimum > maximum:
            minimum, maximum = maximum, minimum

        meeting_load = CommunicationLoad.UNSPECIFIED
        if re.search(
            r"(?i)\b(?:low(?:er)?|fewer|minimal|light)\s+(?:meeting|meetings|communication)"
            r"(?:\s+load)?\b|\b(?:low(?:er)?|fewer|minimal)\s+meetings?\b",
            lowered,
        ):
            meeting_load = CommunicationLoad.LOW
            notes.append("Meeting load preference: Low.")
        elif re.search(r"(?i)\bmedium\s+(?:meeting|meetings|communication)(?:\s+load)?\b", lowered):
            meeting_load = CommunicationLoad.MEDIUM
            notes.append("Meeting load preference: Medium.")
        elif re.search(r"(?i)\bhigh\s+(?:meeting|meetings|communication)(?:\s+load)?\b", lowered):
            meeting_load = CommunicationLoad.HIGH
            notes.append("Meeting load preference: High.")

        if not notes:
            notes.append("No structured preference was recognized. Nothing was assumed.")
        return PreferenceDraft(
            priority_categories=tuple(priorities),
            work_mode=work_mode,
            min_hours_per_week=minimum,
            max_hours_per_week=maximum,
            meeting_load=meeting_load,
            parser_notes=tuple(notes),
        )


class PreferenceEngine:
    """Compare saved preferences with only the opportunity fields that exist."""

    def assess(
        self, preferences: UserPreferences | None, opportunity: Opportunity,
    ) -> PreferenceAssessment:
        if preferences is None or preferences.is_empty:
            return PreferenceAssessment(
                checks=(), summary="No special notes saved. Eligibility is unaffected."
            )
        checks: list[PreferenceCheck] = []

        if preferences.priority_categories:
            first = preferences.priority_categories[0]
            category = opportunity.category
            if category == first:
                status = PreferenceStatus.ALIGNED
                why = f"This is your first category priority ({CATEGORY_LABELS[first]})."
            elif category in preferences.priority_categories:
                status = PreferenceStatus.NOT_ALIGNED
                why = (
                    f"This is a {CATEGORY_LABELS[category]}; it is on your list, "
                    "but not your first priority."
                )
            else:
                status = PreferenceStatus.NOT_ALIGNED
                why = f"This is a {CATEGORY_LABELS[category]}, which is not in your category priorities."
            checks.append(PreferenceCheck(
                key="category",
                label="Category priority",
                preference=", ".join(CATEGORY_LABELS[item] for item in preferences.priority_categories),
                opportunity_value=CATEGORY_LABELS[category],
                status=status,
                explanation=why,
            ))

        if preferences.work_mode not in {WorkModePreference.UNKNOWN, WorkModePreference.NO_PREFERENCE}:
            mode = opportunity.participation_mode
            if mode == ParticipationMode.UNSPECIFIED:
                status = PreferenceStatus.UNKNOWN
                why = "The listing does not state whether it is remote, onsite or hybrid."
                value = None
            elif pref_matches_mode(preferences.work_mode, mode):
                status = PreferenceStatus.ALIGNED
                why = f"The listing is {mode.value}, matching your preference."
                value = mode.value
            else:
                status = PreferenceStatus.NOT_ALIGNED
                why = f"The listing is {mode.value}, not {preferences.work_mode.value}."
                value = mode.value
            checks.append(PreferenceCheck(
                key="work_mode", label="Work mode",
                preference=MODE_LABELS[preferences.work_mode],
                opportunity_value=value, status=status, explanation=why,
            ))

        if preferences.max_hours_per_week is not None or preferences.min_hours_per_week is not None:
            criterion = next(
                (item for item in opportunity.criteria
                 if item.field == ProfileField.HOURS_PER_WEEK
                 and item.operator in {
                     ComparisonOperator.LESS_OR_EQUAL, ComparisonOperator.LESS_THAN,
                     ComparisonOperator.GREATER_OR_EQUAL, ComparisonOperator.GREATER_THAN,
                     ComparisonOperator.EQUALS,
                 }
                 and isinstance(item.expected_value, (int, float))
                 and not isinstance(item.expected_value, bool)),
                None,
            )
            pref_text = _hours_label(preferences)
            if criterion is None:
                checks.append(PreferenceCheck(
                    key="hours", label="Weekly time",
                    preference=pref_text, opportunity_value=None,
                    status=PreferenceStatus.UNKNOWN,
                    explanation="The listing does not state a weekly hour requirement.",
                ))
            else:
                assert isinstance(criterion.expected_value, (int, float))
                required = float(criterion.expected_value)
                phrase = _listing_hours_phrase(required, criterion.operator)
                if _hours_overlap(
                    preferences.min_hours_per_week, preferences.max_hours_per_week,
                    required, criterion.operator,
                ):
                    status = PreferenceStatus.ALIGNED
                    why = (
                        f"The listing asks for {phrase}, compatible with your preference "
                        f"({pref_text})."
                    )
                else:
                    status = PreferenceStatus.NOT_ALIGNED
                    why = (
                        f"The listing asks for {phrase}, outside your preference "
                        f"({pref_text})."
                    )
                checks.append(PreferenceCheck(
                    key="hours", label="Weekly time",
                    preference=pref_text, opportunity_value=phrase,
                    status=status, explanation=why, source_excerpt=criterion.source_excerpt,
                ))

        if preferences.meeting_load != CommunicationLoad.UNSPECIFIED:
            load = opportunity.communication_load
            if load == CommunicationLoad.UNSPECIFIED:
                status = PreferenceStatus.UNKNOWN
                why = "The listing does not state its meeting or communication load."
                value = None
            elif _load_rank(load) <= _load_rank(preferences.meeting_load):
                status = PreferenceStatus.ALIGNED
                why = f"The listing states {load.value} communication load, within your preference."
                value = load.value
            else:
                status = PreferenceStatus.NOT_ALIGNED
                why = f"The listing states {load.value} communication load, above your preference."
                value = load.value
            checks.append(PreferenceCheck(
                key="meeting_load", label="Meeting load",
                preference=LOAD_LABELS[preferences.meeting_load],
                opportunity_value=value, status=status, explanation=why,
            ))

        if not checks:
            summary = "Special notes are saved, but none has a comparable opportunity attribute yet."
        else:
            summary = (
                f"{sum(item.status == PreferenceStatus.ALIGNED for item in checks)} aligned, "
                f"{sum(item.status == PreferenceStatus.NOT_ALIGNED for item in checks)} not aligned, "
                f"{sum(item.status == PreferenceStatus.UNKNOWN for item in checks)} unknown. "
                "These are preferences, not eligibility requirements."
            )
        return PreferenceAssessment(checks=tuple(checks), summary=summary)


def pref_matches_mode(preference: WorkModePreference, mode: ParticipationMode) -> bool:
    return {
        WorkModePreference.REMOTE: mode == ParticipationMode.REMOTE,
        WorkModePreference.ONSITE: mode == ParticipationMode.ONSITE,
        WorkModePreference.HYBRID: mode == ParticipationMode.HYBRID,
    }.get(preference, False)


def _category_for_term(term: str) -> OpportunityType:
    normalized = term.casefold()
    if normalized.startswith("job"):
        return OpportunityType.JOB
    if normalized.startswith("internship"):
        return OpportunityType.INTERNSHIP
    if normalized.startswith("scholarship"):
        return OpportunityType.SCHOLARSHIP
    if normalized.startswith("fellowship"):
        return OpportunityType.FELLOWSHIP
    raise ValueError(f"Unsupported category term: {term}")


def _hours_label(preferences: UserPreferences) -> str:
    minimum, maximum = preferences.min_hours_per_week, preferences.max_hours_per_week
    if minimum is not None and maximum is not None:
        return f"{minimum}-{maximum} hours/week"
    if maximum is not None:
        return f"Up to {maximum} hours/week"
    return f"At least {minimum} hours/week"


def _listing_hours_phrase(required: float, operator: ComparisonOperator) -> str:
    if operator in {ComparisonOperator.LESS_OR_EQUAL, ComparisonOperator.LESS_THAN}:
        return f"at most {required:g} hours/week"
    if operator in {ComparisonOperator.GREATER_OR_EQUAL, ComparisonOperator.GREATER_THAN}:
        return f"at least {required:g} hours/week"
    return f"{required:g} hours/week"


def _hours_overlap(
    preference_min: int | None, preference_max: int | None,
    required: float, operator: ComparisonOperator,
) -> bool:
    """Check whether the listing's weekly-hours range overlaps the preference."""
    if operator in {ComparisonOperator.LESS_OR_EQUAL, ComparisonOperator.LESS_THAN}:
        listing_min, listing_max = 0.0, required
    elif operator in {ComparisonOperator.GREATER_OR_EQUAL, ComparisonOperator.GREATER_THAN}:
        listing_min, listing_max = required, None
    else:
        listing_min, listing_max = required, required
    below_ceiling = (
        listing_max is None or preference_min is None or listing_max >= preference_min
    )
    above_floor = (
        listing_min is None or preference_max is None or listing_min <= preference_max
    )
    return below_ceiling and above_floor


def _load_rank(load: CommunicationLoad) -> int:
    return {CommunicationLoad.LOW: 1, CommunicationLoad.MEDIUM: 2, CommunicationLoad.HIGH: 3}.get(load, 0)
