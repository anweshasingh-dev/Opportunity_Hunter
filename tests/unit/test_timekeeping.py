"""Live clocks, presentation zones and DST folds are independent."""
from datetime import date, datetime, timezone
import unittest
from unittest.mock import patch
from opportunity_hunter.infrastructure.accounts import AccountIdentity
from opportunity_hunter.presentation import state
from opportunity_hunter.presentation.view_models.catalog import format_datetime
from tests.support_identity import TEST_ACCOUNT

class TimekeepingTests(unittest.TestCase):
    def test_live_matching_ignores_a_stale_synthetic_date(self):
        actual = datetime(2027,2,10,12,34,tzinfo=timezone.utc)
        account = AccountIdentity("a"*64,"A real account")
        with patch("opportunity_hunter.presentation.auth.require_identity",return_value=account):
            with patch.object(state.st,"session_state",{"scenario_date":date(2026,11,28)}):
                with patch.object(state,"utc_now",return_value=actual):
                    self.assertEqual(state.scenario_time(),actual)

    def test_demo_clock_is_explicit_and_independent_of_display_zone(self):
        with patch("opportunity_hunter.presentation.auth.require_identity",return_value=TEST_ACCOUNT):
            with patch.object(state.st,"session_state",{"scenario_date":date(2026,11,28),"display_timezone":"America/New_York"}):
                self.assertEqual(state.scenario_time().astimezone(timezone.utc),
                                 datetime(2026,11,28,15,tzinfo=timezone.utc))

    def test_both_repeated_local_hours_show_different_utc_offsets(self):
        first = format_datetime(datetime(2026,11,1,5,30,tzinfo=timezone.utc),"America/New_York")
        second = format_datetime(datetime(2026,11,1,6,30,tzinfo=timezone.utc),"America/New_York")
        self.assertIn("01:30 EDT (UTC-04:00)",first)
        self.assertIn("01:30 EST (UTC-05:00)",second)

    def test_invalid_zone_and_naive_display_datetime_are_rejected(self):
        with self.assertRaises(ValueError):
            format_datetime(datetime.now(timezone.utc),"Not/AZone")
        with self.assertRaises(ValueError):
            format_datetime(datetime(2026,11,28))

    def test_session_formatter_uses_the_selected_zone(self):
        with patch.object(state.st,"session_state",{"display_timezone":"UTC"}):
            self.assertIn("UTC (UTC+00:00)",state.format_datetime(datetime.now(timezone.utc)))
