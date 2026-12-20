"""A timezone choice persists, while a live account has no demo date control."""
from datetime import datetime, timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from opportunity_hunter.infrastructure.accounts import AccountIdentity
from tests.support import PROJECT_ROOT
from tests.support_identity import TEST_ACCOUNT

class ReminderTimekeepingUITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        environment = patch.dict("os.environ",{"OPPORTUNITY_HUNTER_DB":str(Path(directory.name)/"time.db")})
        environment.start()
        self.addCleanup(environment.stop)

    def app(self):
        return AppTest.from_file(PROJECT_ROOT/"streamlit_app.py",default_timeout=20).run()

    def test_timezone_selection_is_retained_for_the_same_account(self):
        with patch("opportunity_hunter.presentation.auth.require_identity",return_value=TEST_ACCOUNT):
            app = self.app()
            app.selectbox(key="display_timezone").select("America/New_York").run()
            self.assertFalse(app.exception)
            app.button(key="discover_view_internship-eligible").click().run()
            self.assertFalse(app.exception)
            self.assertIn("UTC-05:00",str([item.value for item in app.markdown]+[item.value for item in app.caption]))
            fresh = self.app()
            self.assertEqual(fresh.selectbox(key="display_timezone").value,"America/New_York")
            self.assertIn("scenario_date",[item.key for item in fresh.date_input])

    def test_signed_in_live_account_has_no_scenario_date_control(self):
        account = AccountIdentity("b"*64,"Live account")
        with patch("opportunity_hunter.presentation.auth.require_identity",return_value=account):
            app = self.app()
            self.assertFalse(app.exception)
            self.assertNotIn("scenario_date",[item.key for item in app.date_input])
            self.assertTrue(any("real current time" in item.value for item in app.caption))
