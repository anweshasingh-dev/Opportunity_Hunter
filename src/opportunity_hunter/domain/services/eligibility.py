"""Eligibility decisions from structured requirements and verified profile facts."""

from datetime import datetime
from uuid import uuid4

from opportunity_hunter.domain.models.common import aware_datetime
from opportunity_hunter.domain.models.criteria import CriterionKind, EligibilityCriterion
from opportunity_hunter.domain.models.eligibility import (
    AvailabilityStatus, CheckStatus, CriterionResult, EligibilityEvaluation, EligibilityStatus,
)
from opportunity_hunter.domain.models.opportunity import DeadlinePolicy, Opportunity
from opportunity_hunter.domain.models.profile import UserProfile, VerificationState
from opportunity_hunter.domain.services.comparisons import compare

RULE_VERSION = "1.2.0"


def availability_at(opportunity: Opportunity, as_of: datetime) -> AvailabilityStatus:
    aware_datetime(as_of)
    if opportunity.opens_at and as_of < opportunity.opens_at:
        return AvailabilityStatus.UPCOMING
    if opportunity.deadline_policy == DeadlinePolicy.ROLLING:
        return AvailabilityStatus.ROLLING
    deadline = opportunity.primary_deadline
    if deadline is None:
        return AvailabilityStatus.UNKNOWN
    return AvailabilityStatus.CLOSED if as_of >= deadline.at else AvailabilityStatus.OPEN


class EligibilityEngine:
    """Pure decision logic: no database, UI, network, or language-model calls."""

    def evaluate(
        self, profile: UserProfile, opportunity: Opportunity, *, as_of: datetime
    ) -> EligibilityEvaluation:
        aware_datetime(as_of)
        if opportunity.source.kind == "email" and opportunity.verified_official_source is None:
            return EligibilityEvaluation(
                id=str(uuid4()), profile_id=profile.id, profile_version=profile.version,
                opportunity_id=opportunity.id, snapshot_id=opportunity.source.id,
                rule_version=RULE_VERSION, evaluated_at=as_of, status=EligibilityStatus.UNKNOWN,
                availability=AvailabilityStatus.UNKNOWN, results=(),
                summary="This legacy email listing needs official-source verification before it can be matched.",
            )
        results = tuple(
            self._evaluate_criterion(profile, criterion, as_of)
            for criterion in opportunity.criteria
        )
        hard = tuple(result for result in results if result.kind == CriterionKind.HARD)
        if any(result.status == CheckStatus.FAIL for result in hard):
            status = EligibilityStatus.INELIGIBLE
            summary = "At least one hard eligibility requirement fails."
        elif opportunity.unresolved_requirements or any(
            result.status == CheckStatus.AMBIGUOUS for result in hard
        ):
            status = EligibilityStatus.AMBIGUOUS
            summary = "The source wording needs review before eligibility can be established."
        elif any(result.status == CheckStatus.UNKNOWN for result in hard):
            status = EligibilityStatus.UNKNOWN
            summary = "Required verified profile information is missing."
        elif not hard and not opportunity.eligibility_open_to_all:
            status = EligibilityStatus.UNKNOWN
            summary = "No hard requirements or explicit open-to-all statement are available."
        else:
            status = EligibilityStatus.ELIGIBLE
            summary = (
                "The source explicitly allows all applicants."
                if opportunity.eligibility_open_to_all
                else "All recorded hard requirements pass against verified profile facts."
            )
        return EligibilityEvaluation(
            id=str(uuid4()),
            profile_id=profile.id,
            profile_version=profile.version,
            opportunity_id=opportunity.id,
            snapshot_id=opportunity.source.id,
            rule_version=RULE_VERSION,
            evaluated_at=as_of,
            status=status,
            availability=availability_at(opportunity, as_of),
            results=results,
            summary=summary,
        )

    @staticmethod
    def _evaluate_criterion(
        profile: UserProfile, criterion: EligibilityCriterion, as_of: datetime
    ) -> CriterionResult:
        fact = profile.fact_for(criterion.field)
        actual = fact.value if fact else None
        common = {
            "criterion_id": criterion.id,
            "kind": criterion.kind,
            "field": criterion.field,
            "source_url": criterion.source_url,
            "source_excerpt": criterion.source_excerpt,
            "expected_value": criterion.expected_value,
            "actual_value": actual,
            "profile_fact_id": fact.id if fact else None,
            "profile_evidence_ref": fact.evidence_ref if fact else None,
        }
        if criterion.ambiguity_reason:
            return CriterionResult(
                **common, status=CheckStatus.AMBIGUOUS, reason=criterion.ambiguity_reason
            )
        if fact is None:
            return CriterionResult(
                **common, status=CheckStatus.UNKNOWN,
                reason=f"No profile fact is available for {criterion.field.value}.",
            )
        if (
            fact.verification != VerificationState.VERIFIED
            or fact.verified_at is None
            or fact.verified_at > as_of
        ):
            return CriterionResult(
                **common, status=CheckStatus.UNKNOWN,
                reason=f"The {criterion.field.value} fact is not verified at the evaluation time.",
            )
        expected = criterion.expected_value
        assert expected is not None  # Clear criteria are validated to have a value.
        passed = compare(fact.value, criterion.operator, expected)
        return CriterionResult(
            **common,
            status=CheckStatus.PASS if passed else CheckStatus.FAIL,
            reason=(
                f"{criterion.label}: profile value {actual!r}; "
                f"required {criterion.operator.value} {criterion.expected_value!r}. "
                f"{'Passes' if passed else 'Does not meet'} this requirement."
            ),
        )
