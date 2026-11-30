"""Deterministic, evidence-aware opportunity ranking."""

import re
from datetime import datetime

from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.eligibility import (
    AvailabilityStatus,
    CheckStatus,
    EligibilityEvaluation,
    EligibilityStatus,
)
from opportunity_hunter.domain.models.opportunity import Opportunity, OpportunityType
from opportunity_hunter.domain.models.profile import (
    ProfileField,
    UserProfile,
    VerificationState,
)
from opportunity_hunter.domain.models.ranking import (
    COMPONENT_WEIGHTS,
    FitComponent,
    FitScore,
    FitScoreComponent,
)

RANKING_RULE_VERSION = "1.0.0"
FRESH_SOURCE_DAYS = 7
REVIEW_SOURCE_DAYS = 30

GOAL_ALIASES = {
    OpportunityType.SCHOLARSHIP: frozenset({"scholarship", "scholarships"}),
    OpportunityType.HACKATHON: frozenset({"hackathon", "hackathons"}),
    OpportunityType.INTERNSHIP: frozenset({"internship", "internships"}),
    OpportunityType.RESEARCH_CONFERENCE: frozenset(
        {"conference", "conferences", "research conference", "research conferences"}
    ),
    OpportunityType.LEARNING: frozenset({"course", "courses", "learning"}),
    OpportunityType.JOB: frozenset({"job", "jobs"}),
    OpportunityType.FELLOWSHIP: frozenset({"fellowship", "fellowships"}),
    OpportunityType.GRANT: frozenset({"grant", "grants"}),
    OpportunityType.COMPETITION: frozenset({"competition", "competitions"}),
}

ALIGNMENT_FIELDS = frozenset(
    {ProfileField.SKILLS, ProfileField.INTERESTS, ProfileField.RESEARCH_AREAS}
)


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _component(component: FitComponent, score: int, reason: str) -> FitScoreComponent:
    return FitScoreComponent(
        component=component,
        score=score,
        weight=COMPONENT_WEIGHTS[component],
        reason=reason,
    )


class RankingEngine:
    """Pure scoring logic with no persistence, UI, network, or model calls."""

    def score(
        self,
        profile: UserProfile,
        opportunity: Opportunity,
        evaluation: EligibilityEvaluation,
        *,
        as_of: datetime,
    ) -> FitScore | None:
        aware_datetime(as_of)
        if evaluation.profile_id != profile.id or evaluation.opportunity_id != opportunity.id:
            raise ValueError("ranking inputs must describe the same profile and opportunity")
        if evaluation.status == EligibilityStatus.INELIGIBLE:
            return None

        components = (
            self._goal_alignment(profile, opportunity),
            self._skill_alignment(profile, opportunity, as_of),
            self._eligibility_confidence(evaluation),
            self._deadline_readiness(opportunity, evaluation, as_of),
            self._effort_fit(evaluation),
            self._source_freshness(opportunity, as_of),
        )
        total = sum(item.score for item in components)
        goal = components[0].score
        skills = components[1].score
        if goal == COMPONENT_WEIGHTS[FitComponent.GOAL_ALIGNMENT] and skills >= 10:
            summary = "Strong goal alignment with matching skills or interests."
        elif goal == COMPONENT_WEIGHTS[FitComponent.GOAL_ALIGNMENT]:
            summary = "Strong goal alignment; limited matching skill evidence is published."
        elif skills > 0:
            summary = "Matching skills or interests support this opportunity."
        else:
            summary = "Limited goal and skill evidence lowers this fit."
        if evaluation.status != EligibilityStatus.ELIGIBLE:
            summary += " Eligibility still needs review."
        return FitScore(
            rule_version=RANKING_RULE_VERSION,
            total=total,
            components=components,
            summary=summary,
        )

    @staticmethod
    def _goal_alignment(profile: UserProfile, opportunity: Opportunity) -> FitScoreComponent:
        goals = {_normalize(goal) for goal in profile.goals}
        matched = sorted(goals & GOAL_ALIASES[opportunity.category])
        score = COMPONENT_WEIGHTS[FitComponent.GOAL_ALIGNMENT] if matched else 0
        reason = (
            f"Profile goal matches the {opportunity.category.value.replace('_', ' ')} category."
            if matched
            else "No profile goal names this opportunity category."
        )
        return _component(FitComponent.GOAL_ALIGNMENT, score, reason)

    @staticmethod
    def _skill_alignment(
        profile: UserProfile, opportunity: Opportunity, as_of: datetime
    ) -> FitScoreComponent:
        profile_terms: set[str] = set()
        for field in ALIGNMENT_FIELDS:
            fact = profile.fact_for(field)
            if (
                fact is None
                or fact.verification != VerificationState.VERIFIED
                or fact.verified_at is None
                or fact.verified_at > as_of
                or not isinstance(fact.value, tuple)
            ):
                continue
            profile_terms.update(_normalize(value) for value in fact.value)

        if not profile_terms:
            return _component(
                FitComponent.SKILL_ALIGNMENT,
                0,
                "No verified skills, interests or research areas are available.",
            )

        target_terms: set[str] = set()
        for criterion in opportunity.criteria:
            if criterion.field not in ALIGNMENT_FIELDS:
                continue
            expected = criterion.expected_value
            if isinstance(expected, tuple):
                target_terms.update(_normalize(value) for value in expected)
            elif isinstance(expected, str):
                target_terms.add(_normalize(expected))

        searchable = f" {_normalize(' '.join((opportunity.title, *opportunity.tags)))} "
        target_terms.update(
            term for term in profile_terms if f" {term} " in searchable
        )
        target_terms.discard("")
        if not target_terms:
            return _component(
                FitComponent.SKILL_ALIGNMENT,
                0,
                "The listing does not publish comparable skill or interest signals.",
            )

        matched = sorted(profile_terms & target_terms)
        weight = COMPONENT_WEIGHTS[FitComponent.SKILL_ALIGNMENT]
        score = (weight * len(matched) + len(target_terms) // 2) // len(target_terms)
        reason = (
            f"{len(matched)} of {len(target_terms)} published signals match: "
            f"{', '.join(matched)}."
            if matched
            else f"None of the {len(target_terms)} published skill or interest signals match."
        )
        return _component(FitComponent.SKILL_ALIGNMENT, score, reason)

    @staticmethod
    def _eligibility_confidence(evaluation: EligibilityEvaluation) -> FitScoreComponent:
        scores = {
            EligibilityStatus.ELIGIBLE: 25,
            EligibilityStatus.UNKNOWN: 8,
            EligibilityStatus.AMBIGUOUS: 5,
        }
        reasons = {
            EligibilityStatus.ELIGIBLE: "All recorded hard requirements pass or the source is open to all.",
            EligibilityStatus.UNKNOWN: "Required evidence or published eligibility information is missing.",
            EligibilityStatus.AMBIGUOUS: "Source wording prevents a confident eligibility decision.",
        }
        return _component(
            FitComponent.ELIGIBILITY_CONFIDENCE,
            scores[evaluation.status],
            reasons[evaluation.status],
        )

    @staticmethod
    def _deadline_readiness(
        opportunity: Opportunity, evaluation: EligibilityEvaluation, as_of: datetime
    ) -> FitScoreComponent:
        availability = evaluation.availability
        if availability == AvailabilityStatus.ROLLING:
            return _component(
                FitComponent.DEADLINE_READINESS, 15, "Applications are rolling."
            )
        if availability == AvailabilityStatus.UPCOMING:
            return _component(
                FitComponent.DEADLINE_READINESS,
                12,
                "The application window is upcoming, leaving preparation time.",
            )
        if availability == AvailabilityStatus.CLOSED:
            return _component(
                FitComponent.DEADLINE_READINESS, 0, "The relevant deadline has passed."
            )
        deadline = opportunity.primary_deadline
        if availability == AvailabilityStatus.UNKNOWN or deadline is None:
            return _component(
                FitComponent.DEADLINE_READINESS,
                3,
                "No reliable application deadline is available.",
            )
        days = (deadline.at - as_of).total_seconds() / 86_400
        if days >= 14:
            score, label = 15, "At least two weeks remain before the deadline."
        elif days >= 7:
            score, label = 12, "At least one week remains before the deadline."
        elif days >= 3:
            score, label = 8, "Fewer than seven days remain before the deadline."
        else:
            score, label = 4, "Fewer than three days remain before the deadline."
        return _component(FitComponent.DEADLINE_READINESS, score, label)

    @staticmethod
    def _effort_fit(evaluation: EligibilityEvaluation) -> FitScoreComponent:
        effort = next(
            (item for item in evaluation.results if item.field == ProfileField.HOURS_PER_WEEK),
            None,
        )
        if effort is None:
            return _component(
                FitComponent.EFFORT_FIT,
                5,
                "No comparable weekly effort requirement is available; a neutral score is used.",
            )
        scores = {
            CheckStatus.PASS: 10,
            CheckStatus.FAIL: 0,
            CheckStatus.UNKNOWN: 3,
            CheckStatus.AMBIGUOUS: 3,
        }
        reasons = {
            CheckStatus.PASS: "Verified weekly availability meets the published effort requirement.",
            CheckStatus.FAIL: "Weekly availability does not meet the published effort requirement.",
            CheckStatus.UNKNOWN: "Weekly availability cannot yet be verified.",
            CheckStatus.AMBIGUOUS: "The published effort requirement is ambiguous.",
        }
        return _component(FitComponent.EFFORT_FIT, scores[effort.status], reasons[effort.status])

    @staticmethod
    def _source_freshness(opportunity: Opportunity, as_of: datetime) -> FitScoreComponent:
        age = as_of - opportunity.source.retrieved_at
        if age.total_seconds() < 0:
            return _component(
                FitComponent.SOURCE_FRESHNESS,
                0,
                "The source retrieval timestamp is after the scenario time and needs review.",
            )
        if age.days <= FRESH_SOURCE_DAYS:
            score, reason = 5, "The source was retrieved within the last seven days."
        elif age.days <= REVIEW_SOURCE_DAYS:
            score, reason = 3, "The source is due for review but is not yet stale."
        else:
            score, reason = 0, "The source snapshot is more than 30 days old."
        return _component(FitComponent.SOURCE_FRESHNESS, score, reason)
