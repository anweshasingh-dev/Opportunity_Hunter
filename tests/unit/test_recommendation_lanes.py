"""Deterministic recommendation lanes for the Discover page."""

import unittest
from datetime import datetime, timedelta

from opportunity_hunter.application.catalog import OpportunityMatch
from opportunity_hunter.domain.services.eligibility import EligibilityEngine
from opportunity_hunter.domain.services.ranking import RankingEngine
from opportunity_hunter.presentation.view_models.catalog import (
    RecommendationLane,
    group_recommendation_lanes,
    recommendation_lane,
)
from tests.support import expectations, fixtures, opportunity_with


class RecommendationLaneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = fixtures()
        cls.as_of = datetime.fromisoformat(expectations()["as_of"])

    def match(self, opportunity_id: str, *, retrieved_at: datetime | None = None) -> OpportunityMatch:
        opportunity = next(item for item in self.fixture.opportunities if item.id == opportunity_id)
        if retrieved_at is not None:
            opportunity = opportunity_with(
                opportunity,
                source={
                    **opportunity.source.model_dump(mode="json"),
                    "retrieved_at": retrieved_at.isoformat(),
                },
            )
        evaluation = EligibilityEngine().evaluate(
            self.fixture.profile, opportunity, as_of=self.as_of,
        )
        fit = RankingEngine().score(
            self.fixture.profile, opportunity, evaluation, as_of=self.as_of,
        )
        return OpportunityMatch(opportunity=opportunity, evaluation=evaluation, saved=False, fit=fit)

    def test_fixture_catalog_is_partitioned_into_four_lanes(self) -> None:
        matches = tuple(self.match(item.id) for item in self.fixture.opportunities)

        lanes = group_recommendation_lanes(matches, as_of=self.as_of)

        self.assertEqual(len(lanes[RecommendationLane.ELIGIBLE_OPEN]), 9)
        self.assertEqual(len(lanes[RecommendationLane.NEEDS_REVIEW]), 7)
        self.assertEqual(len(lanes[RecommendationLane.CLOSED_STALE]), 1)
        self.assertEqual(len(lanes[RecommendationLane.INELIGIBLE]), 7)
        self.assertEqual(sum(map(len, lanes.values())), len(matches))

    def test_stale_and_future_sources_do_not_enter_primary_recommendations(self) -> None:
        stale = self.match(
            "internship-eligible", retrieved_at=self.as_of - timedelta(days=31),
        )
        future = self.match(
            "internship-eligible", retrieved_at=self.as_of + timedelta(minutes=1),
        )
        stale_ineligible = self.match(
            "internship-experience", retrieved_at=self.as_of - timedelta(days=31),
        )

        self.assertEqual(
            recommendation_lane(stale, as_of=self.as_of), RecommendationLane.CLOSED_STALE,
        )
        self.assertEqual(
            recommendation_lane(future, as_of=self.as_of), RecommendationLane.NEEDS_REVIEW,
        )
        self.assertEqual(
            recommendation_lane(stale_ineligible, as_of=self.as_of), RecommendationLane.INELIGIBLE,
        )


if __name__ == "__main__":
    unittest.main()
