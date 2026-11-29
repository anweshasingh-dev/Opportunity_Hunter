"""Deterministic ranking after hard eligibility checks."""

import unittest
from datetime import datetime, timedelta

from opportunity_hunter.domain.models.ranking import COMPONENT_WEIGHTS, FitComponent
from opportunity_hunter.domain.services.eligibility import EligibilityEngine
from opportunity_hunter.domain.services.ranking import RankingEngine
from tests.support import expectations, fixtures, opportunity_with, profile_with


class RankingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = fixtures()
        cls.by_id = {item.id: item for item in cls.fixture.opportunities}
        cls.as_of = datetime.fromisoformat(expectations()["as_of"])
        cls.eligibility = EligibilityEngine()
        cls.ranking = RankingEngine()

    def score(self, opportunity_id: str):
        opportunity = self.by_id[opportunity_id]
        evaluation = self.eligibility.evaluate(
            self.fixture.profile, opportunity, as_of=self.as_of
        )
        return self.ranking.score(
            self.fixture.profile, opportunity, evaluation, as_of=self.as_of
        )

    def test_eligible_match_has_complete_reproducible_breakdown(self) -> None:
        first = self.score("internship-eligible")
        second = self.score("internship-eligible")
        self.assertIsNotNone(first)
        assert first is not None and second is not None
        self.assertEqual(first.total, 95)
        self.assertEqual(first, second)
        self.assertEqual(
            {item.component: item.weight for item in first.components}, COMPONENT_WEIGHTS
        )
        self.assertEqual(first.total, sum(item.score for item in first.components))

    def test_hard_failure_is_not_ranked(self) -> None:
        self.assertIsNone(self.score("internship-experience"))

    def test_unknown_and_ambiguous_matches_remain_ranked_with_lower_confidence(self) -> None:
        unknown = self.score("scholarship-income")
        ambiguous = self.score("scholarship-ambiguous")
        assert unknown is not None and ambiguous is not None
        unknown_confidence = next(
            item for item in unknown.components
            if item.component == FitComponent.ELIGIBILITY_CONFIDENCE
        )
        ambiguous_confidence = next(
            item for item in ambiguous.components
            if item.component == FitComponent.ELIGIBILITY_CONFIDENCE
        )
        self.assertEqual(unknown_confidence.score, 8)
        self.assertEqual(ambiguous_confidence.score, 5)
        self.assertIn("needs review", unknown.summary)
        self.assertIn("needs review", ambiguous.summary)

    def test_goal_and_source_changes_affect_only_their_components(self) -> None:
        opportunity = self.by_id["internship-eligible"]
        evaluation = self.eligibility.evaluate(
            self.fixture.profile, opportunity, as_of=self.as_of
        )
        without_goal = profile_with(
            self.fixture.profile,
            goals=tuple(goal for goal in self.fixture.profile.goals if goal != "internships"),
        )
        lower_goal = self.ranking.score(
            without_goal, opportunity, evaluation.model_copy(update={"profile_id": without_goal.id}),
            as_of=self.as_of,
        )
        stale_source = opportunity_with(
            opportunity,
            source={
                **opportunity.source.model_dump(mode="json"),
                "retrieved_at": (self.as_of - timedelta(days=31)).isoformat(),
            },
        )
        stale_evaluation = self.eligibility.evaluate(
            self.fixture.profile, stale_source, as_of=self.as_of
        )
        lower_freshness = self.ranking.score(
            self.fixture.profile, stale_source, stale_evaluation, as_of=self.as_of
        )
        assert lower_goal is not None and lower_freshness is not None
        self.assertEqual(lower_goal.total, 70)
        self.assertEqual(lower_freshness.total, 90)
