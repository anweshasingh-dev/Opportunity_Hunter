"""Boundary validation that prevents misleading eligibility decisions."""

import unittest

from pydantic import ValidationError

from opportunity_hunter.domain.models.criteria import EligibilityCriterion
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.domain.models.profile import ProfileFact
from tests.support import fixtures, opportunity_with, profile_with


class ModelValidationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.fixture = fixtures()
        cls.opportunity = cls.fixture.opportunities[0]
        cls.marks = next(
            fact for fact in cls.fixture.profile.facts if fact.field == "marks_percentage"
        )

    def test_every_requested_category_has_a_fixture(self) -> None:
        categories = {item.category for item in self.fixture.opportunities}
        self.assertEqual(categories, set(OpportunityType))

    def test_marks_reject_out_of_range_nonfinite_text_and_boolean(self) -> None:
        for value in (-1, 101, float("inf"), float("nan"), "82", True):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                ProfileFact.model_validate({**self.marks.model_dump(), "value": value})

    def test_missing_titles_extra_fields_and_unsupported_categories_are_rejected(self) -> None:
        for updates in ({"title": " "}, {"untrusted_command": "run me"}, {"category": "anything"}):
            with self.subTest(updates=updates), self.assertRaises(ValidationError):
                opportunity_with(self.opportunity, **updates)

    def test_unverified_facts_cannot_claim_a_verification_date(self) -> None:
        with self.assertRaises(ValidationError):
            ProfileFact.model_validate(
                {**self.marks.model_dump(), "verification": "unverified"}
            )

    def test_duplicate_profile_fields_are_rejected(self) -> None:
        facts = list(self.fixture.profile.model_dump(mode="json")["facts"])
        facts.append({**facts[0], "id": "different-id"})
        with self.assertRaises(ValidationError):
            profile_with(self.fixture.profile, facts=facts)

    def test_naive_deadlines_and_unknown_primary_deadline_are_rejected(self) -> None:
        deadlines = [{"id": "primary", "label": "Close", "kind": "application", "at": "2026-12-15T12:00:00"}]
        for updates in ({"deadlines": deadlines}, {"primary_deadline_id": "missing"}):
            with self.subTest(updates=updates), self.assertRaises(ValidationError):
                opportunity_with(self.opportunity, **updates)

    def test_opening_after_closing_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            opportunity_with(self.opportunity, opens_at="2027-01-01T00:00:00Z")

    def test_conflicting_open_to_all_statement_is_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            opportunity_with(self.opportunity, eligibility_open_to_all=True)

    def test_urls_reject_executable_schemes_and_embedded_credentials(self) -> None:
        source = self.opportunity.source.model_dump(mode="json")
        for url in ("javascript:alert(1)", "https://secret:password@example.org/path"):
            with self.subTest(url=url), self.assertRaises(ValidationError):
                opportunity_with(self.opportunity, source={**source, "url": url})

    def test_operator_and_field_types_must_agree(self) -> None:
        base = self.opportunity.criteria[0].model_dump(mode="json")
        changes = (
            {"operator": "greater_or_equal", "expected_value": 4},
            {"operator": "contains_all", "expected_value": ["India"]},
            {"operator": "in", "expected_value": []},
            {"operator": "equals", "expected_value": None},
            {"operator": "execute", "expected_value": "India"},
        )
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValidationError):
                EligibilityCriterion.model_validate({**base, **change})
