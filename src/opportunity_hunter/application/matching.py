"""Load records, evaluate them and persist an auditable decision."""

from datetime import datetime

from opportunity_hunter.application.ports import (
    EvaluationRepository, OpportunityRepository, ProfileRepository,
)
from opportunity_hunter.domain.models.eligibility import EligibilityEvaluation
from opportunity_hunter.domain.services.eligibility import EligibilityEngine


class MatchingService:
    def __init__(
        self,
        profiles: ProfileRepository,
        opportunities: OpportunityRepository,
        evaluations: EvaluationRepository,
        engine: EligibilityEngine | None = None,
    ) -> None:
        self.profiles = profiles
        self.opportunities = opportunities
        self.evaluations = evaluations
        self.engine = engine or EligibilityEngine()

    def evaluate(
        self, profile_id: str, opportunity_id: str, *, as_of: datetime
    ) -> EligibilityEvaluation:
        profile = self.profiles.get(profile_id)
        opportunity = self.opportunities.get(opportunity_id)
        if profile is None:
            raise LookupError(f"Profile not found: {profile_id}")
        if opportunity is None:
            raise LookupError(f"Opportunity not found: {opportunity_id}")
        evaluation = self.engine.evaluate(profile, opportunity, as_of=as_of)
        self.evaluations.save(evaluation)
        return evaluation
