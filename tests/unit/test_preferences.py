"""Preference parsing and preference-only comparison behavior."""

import unittest
from datetime import datetime, timezone

from opportunity_hunter.domain.models.criteria import ComparisonOperator
from opportunity_hunter.domain.models.opportunity import (
    CommunicationLoad,
    Opportunity,
    OpportunityType,
)
from opportunity_hunter.domain.models.preferences import (
    PreferenceStatus,
    UserPreferences,
    WorkModePreference,
)
from opportunity_hunter.domain.services.preferences import PreferenceEngine, PreferenceParser
from tests.support import fixtures, opportunity_with

NOW = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


def preferences(**updates: object) -> UserPreferences:
    payload: dict[str, object] = {
        "profile_id": "student-demo",
        "version": 1,
        "raw_notes": "Structured preference used in a deterministic test.",
        "confirmed_at": NOW,
        "updated_at": NOW,
    }
    payload.update(updates)
    return UserPreferences.model_validate(payload)


class PreferenceParserTests(unittest.TestCase):
    def test_notes_become_an_editable_structured_draft(self) -> None:
        draft = PreferenceParser().parse(
            "Internships first. Remote preferred. At most 20 hours per week. Lower meeting load."
        )
        self.assertEqual(draft.priority_categories, (OpportunityType.INTERNSHIP,))
        self.assertEqual(draft.work_mode, WorkModePreference.REMOTE)
        self.assertIsNone(draft.min_hours_per_week)
        self.assertEqual(draft.max_hours_per_week, 20)
        self.assertEqual(draft.meeting_load, CommunicationLoad.LOW)
        self.assertTrue(any("First category" in note for note in draft.parser_notes))

    def test_unrecognized_notes_do_not_invent_preferences(self) -> None:
        draft = PreferenceParser().parse("I like coffee and quiet offices.")
        self.assertEqual(draft.priority_categories, ())
        self.assertEqual(draft.work_mode, WorkModePreference.UNKNOWN)
        self.assertIsNone(draft.min_hours_per_week)
        self.assertIsNone(draft.max_hours_per_week)
        self.assertEqual(draft.meeting_load, CommunicationLoad.UNSPECIFIED)
        self.assertTrue(any("Nothing was assumed" in note for note in draft.parser_notes))


class PreferenceEngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = fixtures()
        cls.by_id = {item.id: item for item in cls.fixture.opportunities}
        cls.engine = PreferenceEngine()

    def check(self, opportunity: Opportunity, key: str, **pref_updates: object):
        assessment = self.engine.assess(preferences(**pref_updates), opportunity)
        return next(item for item in assessment.checks if item.key == key)

    def hours_opportunity(
        self, operator: ComparisonOperator, value: int,
    ) -> Opportunity:
        base = self.by_id["learning-hours"]
        criteria = [{
            **base.criteria[0].model_dump(mode="json"),
            "operator": operator.value,
            "expected_value": value,
        }]
        return opportunity_with(base, criteria=criteria)

    def test_minimum_only_hours_are_saved_and_compared(self) -> None:
        self.assertFalse(preferences(min_hours_per_week=20).is_empty)
        check = self.check(
            self.hours_opportunity(ComparisonOperator.GREATER_OR_EQUAL, 20),
            "hours", min_hours_per_week=25,
        )
        self.assertEqual(check.status, PreferenceStatus.ALIGNED)
        self.assertIn("at least 20 hours/week", check.opportunity_value)
        self.assertIn("25", check.preference)

    def test_weekly_maximum_is_not_aligned_when_the_listing_needs_more(self) -> None:
        check = self.check(
            self.hours_opportunity(ComparisonOperator.GREATER_OR_EQUAL, 20),
            "hours", max_hours_per_week=15,
        )
        self.assertEqual(check.status, PreferenceStatus.NOT_ALIGNED)
        self.assertIn("outside your preference", check.explanation)

    def test_weekly_minimum_is_not_aligned_when_the_listing_allows_too_few(self) -> None:
        check = self.check(
            self.hours_opportunity(ComparisonOperator.LESS_OR_EQUAL, 10),
            "hours", min_hours_per_week=20,
        )
        self.assertEqual(check.status, PreferenceStatus.NOT_ALIGNED)

    def test_weekly_maximum_accepts_a_ceiling_within_the_limit(self) -> None:
        check = self.check(
            self.hours_opportunity(ComparisonOperator.LESS_OR_EQUAL, 10),
            "hours", max_hours_per_week=8,
        )
        self.assertEqual(check.status, PreferenceStatus.ALIGNED)
        self.assertIn("at most 10 hours/week", check.opportunity_value)

    def test_exact_hours_must_overlap_both_preference_bounds(self) -> None:
        opportunity = self.hours_opportunity(ComparisonOperator.EQUALS, 15)
        too_low = self.check(opportunity, "hours", min_hours_per_week=20)
        too_high = self.check(opportunity, "hours", max_hours_per_week=10)
        inside = self.check(opportunity, "hours", min_hours_per_week=10, max_hours_per_week=20)
        self.assertEqual(too_low.status, PreferenceStatus.NOT_ALIGNED)
        self.assertEqual(too_high.status, PreferenceStatus.NOT_ALIGNED)
        self.assertEqual(inside.status, PreferenceStatus.ALIGNED)

    def test_missing_opportunity_details_remain_unknown(self) -> None:
        base = self.by_id["learning-hours"]
        opportunity = opportunity_with(
            base, criteria=[], participation_mode="unspecified",
        )
        hours = self.check(opportunity, "hours", max_hours_per_week=20)
        mode = self.check(opportunity, "work_mode", work_mode=WorkModePreference.REMOTE)
        load = self.check(opportunity, "meeting_load", meeting_load=CommunicationLoad.LOW)
        self.assertEqual(hours.status, PreferenceStatus.UNKNOWN)
        self.assertEqual(mode.status, PreferenceStatus.UNKNOWN)
        self.assertEqual(load.status, PreferenceStatus.UNKNOWN)

    def test_category_priority_is_guidance_not_eligibility(self) -> None:
        opportunity = self.by_id["internship-eligible"]
        first = self.check(
            opportunity, "category", priority_categories=(OpportunityType.INTERNSHIP,),
        )
        later = self.check(
            opportunity, "category",
            priority_categories=(OpportunityType.JOB, OpportunityType.INTERNSHIP),
        )
        other = self.check(
            opportunity, "category", priority_categories=(OpportunityType.JOB,),
        )
        self.assertEqual(first.status, PreferenceStatus.ALIGNED)
        self.assertEqual(later.status, PreferenceStatus.NOT_ALIGNED)
        self.assertEqual(other.status, PreferenceStatus.NOT_ALIGNED)
        self.assertIn("not eligibility requirements", self.engine.assess(
            preferences(priority_categories=(OpportunityType.JOB,)), opportunity,
        ).summary)

    def test_empty_preferences_do_not_create_checks(self) -> None:
        assessment = self.engine.assess(
            preferences(), self.by_id["internship-eligible"],
        )
        self.assertEqual(assessment.checks, ())
        self.assertIn("Eligibility is unaffected", assessment.summary)


if __name__ == "__main__":
    unittest.main()
