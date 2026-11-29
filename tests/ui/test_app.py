"""Actual page and widget workflows, isolated from user databases."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests.support import FIXTURE_PATH, PROJECT_ROOT


class AppTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        environment = patch.dict("os.environ", {
            "OPPORTUNITY_HUNTER_DB": str(Path(self.directory.name) / "ui.db"),
            "OPPORTUNITY_HUNTER_FIXTURES": str(FIXTURE_PATH),
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.app = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        self.assertFalse(self.app.exception)

    def test_category_and_status_filters_and_empty_search(self) -> None:
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.assertFalse(self.app.exception)
        self.assertIn("discover_view_internship-eligible", [button.key for button in self.app.button])
        self.assertNotIn("discover_view_job-junior", [button.key for button in self.app.button])
        self.app.selectbox(key="discover_eligibility").select("eligible").run()
        self.assertNotIn("discover_view_internship-experience", [button.key for button in self.app.button])
        self.app.text_input(key="discover_query").set_value("no-such-fixture-987").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("No opportunities match" in item.value for item in self.app.info))

    def test_fit_sort_and_breakdown_keep_hard_failures_unranked(self) -> None:
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.selectbox(key="discover_sort").select("fit").run()
        self.assertFalse(self.app.exception)
        view_keys = [
            button.key for button in self.app.button
            if button.key and button.key.startswith("discover_view_")
        ]
        self.assertEqual(view_keys[0], "discover_view_internship-eligible")
        self.assertLess(
            view_keys.index("discover_view_internship-upcoming"),
            view_keys.index("discover_view_internship-experience"),
        )
        self.app.button(key="discover_view_internship-eligible").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Fit score" in item.value for item in self.app.subheader))
        self.assertTrue(any(item.value == "95 / 100" for item in self.app.metric))
        self.assertTrue(any("Fit score components" in item.alt for item in self.app.table))

    def test_save_detail_remove_and_fresh_session(self) -> None:
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.button(key="discover_save_internship-eligible").click().run()
        self.assertFalse(self.app.exception)
        self.app.switch_page("app_pages/saved.py").run()
        self.app.button(key="saved_view_internship-eligible").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Eligibility evidence" in item.value for item in self.app.subheader))
        self.assertTrue(any("Profile evidence" in item.value for item in self.app.caption))
        # A fresh app session still sees the persisted bookmark.
        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.switch_page("app_pages/saved.py").run()
        self.assertIn("saved_save_internship-eligible", [button.key for button in fresh.button])
        fresh.button(key="saved_save_internship-eligible").click().run()
        self.assertTrue(any("shortlist is empty" in item.value for item in fresh.info))

    def test_profile_save_changes_eligibility_and_survives_new_session(self) -> None:
        self.app.switch_page("app_pages/profile.py").run()
        self.app.text_input(key="profile_country").set_value("Canada")
        self.app.checkbox(key="profile_confirm").check()
        self.app.button(key="profile_save").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("version 2 saved" in item.value for item in self.app.success))
        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.switch_page("app_pages/profile.py").run()
        self.assertEqual(fresh.text_input(key="profile_country").value, "Canada")
        fresh.switch_page("app_pages/discover.py").run()
        fresh.text_input(key="discover_query").set_value("Canadian").run()
        fresh.selectbox(key="discover_eligibility").select("eligible").run()
        self.assertIn("discover_view_scholarship-country", [button.key for button in fresh.button])

    def test_invalid_profile_does_not_overwrite_saved_values(self) -> None:
        self.app.switch_page("app_pages/profile.py").run()
        self.app.text_input(key="profile_name").set_value("")
        self.app.button(key="profile_save").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.error)
        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.switch_page("app_pages/profile.py").run()
        self.assertTrue(fresh.text_input(key="profile_name").value)

    def test_unsaved_profile_draft_survives_navigation_but_is_not_persisted(self) -> None:
        self.app.switch_page("app_pages/profile.py").run()
        self.app.text_input(key="profile_name").set_value("Unsubmitted draft").run()
        self.app.switch_page("app_pages/discover.py").run()
        self.app.switch_page("app_pages/profile.py").run()
        self.assertEqual(self.app.text_input(key="profile_name").value, "Unsubmitted draft")
        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.switch_page("app_pages/profile.py").run()
        self.assertNotEqual(fresh.text_input(key="profile_name").value, "Unsubmitted draft")

    def test_activity_records_explicit_checks_and_filters_persist(self) -> None:
        self.app.multiselect(key="discover_categories").set_value(["research_conference"]).run()
        self.app.button(key="record_checks").click().run()
        self.app.switch_page("app_pages/activity.py").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Eligibility checks recorded" in item.value for item in self.app.markdown))
        self.app.switch_page("app_pages/discover.py").run()
        self.assertEqual(self.app.multiselect(key="discover_categories").value, ["research_conference"])

    def test_discovery_agent_run_is_visible_and_auditable(self) -> None:
        self.app.button(key="run_discovery_agent").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Verified 24 trusted fixture opportunities" in item.value
            for item in self.app.success
        ))

        self.app.switch_page("app_pages/activity.py").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Verified 24 trusted fixture opportunities" in item.value
            for item in self.app.markdown
        ))
        self.assertTrue(any("Observe" in item.value for item in self.app.markdown))
