"""Browsing, bookmarking and deliberate evaluation runs used by any interface."""

from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import uuid4

from opportunity_hunter.application.matching import MatchingService
from opportunity_hunter.application.ports import (
    ActivityRepository, EvaluationRepository, OpportunityRepository, PreferenceRepository,
    ProfileRepository, SavedMatchRepository,
)
from opportunity_hunter.domain.models.activity import ActivityEvent, ActivityKind
from opportunity_hunter.domain.models.eligibility import EligibilityEvaluation
from opportunity_hunter.domain.models.opportunity import Opportunity
from opportunity_hunter.domain.models.preferences import PreferenceAssessment
from opportunity_hunter.domain.models.profile import UserProfile
from opportunity_hunter.domain.models.ranking import FitScore
from opportunity_hunter.domain.services.eligibility import EligibilityEngine
from opportunity_hunter.domain.services.preferences import PreferenceEngine
from opportunity_hunter.domain.services.ranking import RankingEngine


@dataclass(frozen=True)
class OpportunityMatch:
    opportunity: Opportunity
    evaluation: EligibilityEvaluation
    saved: bool
    fit: FitScore | None
    preferences: PreferenceAssessment | None = None


class CatalogService:
    def __init__(
        self, profiles: ProfileRepository, opportunities: OpportunityRepository,
        evaluations: EvaluationRepository, saved: SavedMatchRepository,
        activity: ActivityRepository,
        preference_repository: PreferenceRepository | None = None,
    ) -> None:
        self.profiles = profiles
        self.opportunities = opportunities
        self.evaluations = evaluations
        self.saved = saved
        self.activity = activity
        self.preference_repository = preference_repository

    def profile(self, profile_id: str) -> UserProfile:
        profile = self.profiles.get(profile_id)
        if profile is None:
            raise LookupError(f"Profile not found: {profile_id}")
        return profile

    def browse(self, profile_id: str, *, as_of: datetime) -> tuple[OpportunityMatch, ...]:
        """Preview decisions without adding database rows on UI reruns."""
        profile = self.profile(profile_id)
        saved = set(self.saved.list_ids(profile_id))
        preferences = (
            self.preference_repository.get(profile_id)
            if self.preference_repository is not None else None
        )
        eligibility = EligibilityEngine()
        ranking = RankingEngine()
        preference_engine = PreferenceEngine()
        matches = []
        for item in self.opportunities.list():
            evaluation = eligibility.evaluate(profile, item, as_of=as_of)
            matches.append(OpportunityMatch(
                opportunity=item,
                evaluation=evaluation,
                saved=item.id in saved,
                fit=ranking.score(profile, item, evaluation, as_of=as_of),
                preferences=preference_engine.assess(preferences, item),
            ))
        return tuple(matches)

    def record_checks(self, profile_id: str, *, as_of: datetime) -> int:
        self.profile(profile_id)
        matching = MatchingService(self.profiles, self.opportunities, self.evaluations)
        opportunities = self.opportunities.list()
        for item in opportunities:
            matching.evaluate(profile_id, item.id, as_of=as_of)
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id, kind=ActivityKind.ELIGIBILITY_CHECKED,
            title="Eligibility checks recorded",
            description=f"Checked {len(opportunities)} listings using scenario time {as_of.isoformat()}.",
            occurred_at=datetime.now(timezone.utc),
        ))
        return len(opportunities)

    def set_saved(self, profile_id: str, opportunity_id: str, *, saved: bool) -> None:
        self.profile(profile_id)
        opportunity = self.opportunities.get(opportunity_id)
        if opportunity is None:
            raise LookupError(f"Opportunity not found: {opportunity_id}")
        already_saved = opportunity_id in self.saved.list_ids(profile_id)
        if already_saved == saved:
            return
        now = datetime.now(timezone.utc)
        if saved:
            self.saved.save(profile_id, opportunity_id, saved_at=now)
        else:
            self.saved.remove(profile_id, opportunity_id)
        self.activity.save(ActivityEvent(
            id=str(uuid4()), profile_id=profile_id,
            kind=ActivityKind.MATCH_SAVED if saved else ActivityKind.MATCH_REMOVED,
            title="Opportunity saved" if saved else "Opportunity removed from saved",
            description=opportunity.title, occurred_at=now,
        ))
