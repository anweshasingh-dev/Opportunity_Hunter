"""Download-only calendar generation for fixed, reviewed deadlines."""

import unittest
from datetime import datetime

from opportunity_hunter.application.calendar_files import (
    CalendarFileError,
    build_calendar_file,
)
from opportunity_hunter.domain.models.opportunity import DeadlinePolicy
from tests.support import fixtures, opportunity_with


class CalendarFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = fixtures()
        self.as_of = datetime.fromisoformat("2026-11-28T20:30:00+05:30")
        self.opportunity = next(
            item for item in self.fixture.opportunities if item.id == "internship-eligible"
        )

    def test_fixed_deadline_builds_a_stable_download_only_event(self) -> None:
        first = build_calendar_file(self.opportunity)
        second = build_calendar_file(self.opportunity)
        self.assertEqual(first, second)
        self.assertTrue(first.content.startswith("BEGIN:VCALENDAR\r\n"))
        self.assertTrue(first.content.endswith("END:VCALENDAR\r\n"))
        self.assertIn(f"UID:{first.event_uid}", first.content)
        self.assertIn("DTSTART:20261215T182900Z", first.content)
        self.assertIn("DTEND:20261215T185900Z", first.content)
        self.assertIn("SEQUENCE:0", first.content)
        self.assertIn("URL:https://example.org/", first.content)
        self.assertTrue(first.file_name.endswith(".ics"))

    def test_event_text_is_escaped_independent_of_the_stored_source(self) -> None:
        opportunity = opportunity_with(
            self.opportunity,
            title="Build, test; ship",
            provider="Example, Inc.",
        )
        calendar = build_calendar_file(opportunity)
        unfolded = calendar.content.replace("\r\n ", "")
        self.assertIn("SUMMARY:Application deadline: Build\\, test\\; ship", unfolded)
        self.assertIn("Provider: Example\\, Inc.", unfolded)

    def test_rolling_or_unknown_deadlines_cannot_be_exported(self) -> None:
        rolling = opportunity_with(
            self.opportunity,
            deadline_policy=DeadlinePolicy.ROLLING.value,
            deadlines=(),
            primary_deadline_id=None,
        )
        with self.assertRaisesRegex(CalendarFileError, "fixed application deadline"):
            build_calendar_file(rolling)
