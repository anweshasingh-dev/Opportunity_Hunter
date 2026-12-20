"""Find controls stage candidates for review without automatic network calls or imports."""

import tempfile
import unittest
from tests.support_identity import TEST_ACCOUNT
from pathlib import Path
from unittest.mock import patch

from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from opportunity_hunter.infrastructure.config import DiscoverySettings, LLMSettings
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from opportunity_hunter.presentation.components.import_review import review_key
from tests.support import FIXTURE_PATH, PROJECT_ROOT
from tests.support_discovery import fake_coordinator


class FindOpportunitiesTests(unittest.TestCase):
    def setUp(self):
        identity = patch("opportunity_hunter.presentation.auth.require_identity", return_value=TEST_ACCOUNT)
        identity.start()
        self.addCleanup(identity.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.db = Path(self.directory.name)/"find.db"
        patches = [
            patch.dict("os.environ",{"OPPORTUNITY_HUNTER_DB":str(self.db)}),
            patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
                  return_value=LLMSettings(api_key=SecretStr("test-model-key"))),
            patch("opportunity_hunter.infrastructure.config.DiscoverySettings.from_environment",
                  return_value=DiscoverySettings()),
            patch("opportunity_hunter.presentation.components.live_discovery.build_live_coordinator",
                  return_value=fake_coordinator()),
        ]
        for item in patches:
            started = item.start()
            self.addCleanup(item.stop)
            self.factory = started
        self.app = AppTest.from_file(PROJECT_ROOT/"streamlit_app.py",default_timeout=15).run()
        self.app.switch_page("app_pages/find_opportunities.py").run()
        self.app.multiselect(key="live_find_categories").set_value(["learning"]).run()
        self.assertFalse(self.app.exception)

    def test_explicit_run_creates_persistent_pending_queue_not_catalog_records(self):
        self.factory.assert_not_called()
        self.app.button(key="live_find_run").click().run()
        self.assertFalse(self.app.exception)
        self.factory.assert_called_once()
        store = WebStore(WebSettings(self.db,FIXTURE_PATH), account=TEST_ACCOUNT)
        self.assertEqual(len(store.discovery_candidates()),2)
        fresh = AppTest.from_file(PROJECT_ROOT/"streamlit_app.py",default_timeout=15).run()
        self.assertEqual(sum(int(metric.value) for metric in fresh.metric[:4]), 24)
        fresh.switch_page("app_pages/find_opportunities.py").run()
        self.assertFalse(fresh.exception)
        self.assertTrue(any(item.value=="Candidates awaiting review" for item in fresh.subheader))
        review_buttons = [
            button for button in fresh.button
            if button.key is not None and button.key.startswith("review_")
        ]
        self.assertEqual(len(review_buttons), 2)
        self.factory.assert_called_once()

    def test_candidate_review_import_and_repeat_run_do_not_create_duplicates(self):
        self.app.button(key="live_find_run").click().run()
        store = WebStore(WebSettings(self.db,FIXTURE_PATH), account=TEST_ACCOUNT)
        candidate = store.discovery_candidates()[0]
        suffix = review_key(candidate.preview)
        self.app.checkbox(key=f"import_confirm_{suffix}").check().run()
        self.app.button(key=f"import_submit_{suffix}").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(store.discovery_candidates()),1)
        self.app.button(key="live_find_run").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(store.discovery_candidates()),1)
        fresh = AppTest.from_file(PROJECT_ROOT/"streamlit_app.py",default_timeout=15).run()
        self.assertEqual(sum(int(metric.value) for metric in fresh.metric[:4]), 25)

    def test_missing_search_key_disables_web_mode_but_scan_remains_available(self):
        self.app.selectbox(key="live_find_mode").select("web_search").run()
        self.assertTrue(self.app.button(key="live_find_run").disabled)
        self.app.selectbox(key="live_find_mode").select("approved_sources").run()
        self.assertFalse(self.app.button(key="live_find_run").disabled)
        self.factory.assert_not_called()

    def test_empty_category_selection_disables_run(self):
        self.app.multiselect(key="live_find_categories").set_value([]).run()
        self.assertTrue(self.app.button(key="live_find_run").disabled)
        self.factory.assert_not_called()

    def test_dismissal_updates_queue_without_import_or_another_run(self):
        self.app.button(key="live_find_run").click().run()
        store = WebStore(WebSettings(self.db,FIXTURE_PATH), account=TEST_ACCOUNT)
        candidate = store.discovery_candidates()[0]
        self.app.button(key=f"dismiss_{candidate.id}").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(store.discovery_candidates()),1)
        self.factory.assert_called_once()

    def test_last_candidate_import_keeps_catalog_links_after_rerun_and_clears_stale_filters(self):
        self.app.switch_page("app_pages/discover.py").run()
        self.app.text_input(key="discover_query").set_value("no-such-listing").run()
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.selectbox(key="discover_eligibility").select("eligible").run()
        self.app.switch_page("app_pages/find_opportunities.py").run()
        self.app.selectbox(key="live_find_pages").select(1).run()
        self.app.button(key="live_find_run").click().run()
        store = WebStore(WebSettings(self.db, FIXTURE_PATH), account=TEST_ACCOUNT)
        candidate = store.discovery_candidates()[0]
        suffix = review_key(candidate.preview)
        self.app.checkbox(key=f"import_confirm_{suffix}").check().run()
        self.app.button(key=f"import_submit_{suffix}").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(store.discovery_candidates()), 0)
        self.app.run()
        self.assertIn("open_imported_opportunity", [b.key for b in self.app.button])
        self.assertIn("view_imported_opportunities", [b.key for b in self.app.button])
        self.app.button(key="open_imported_opportunity").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(h.value == "Python course" for h in self.app.header))
        # Synchronize AppTest with the page reached by the programmatic switch.
        self.app.switch_page("app_pages/discover.py").run()
        self.app.button(key="discover_back").click().run()
        self.assertEqual(self.app.segmented_control(key="discover_view").value, "imported")
        self.assertEqual(self.app.text_input(key="discover_query").value, "")
        self.assertEqual(self.app.multiselect(key="discover_categories").value, [])
        self.assertEqual(self.app.selectbox(key="discover_eligibility").value, "all")
        self.assertEqual(self.app.selectbox(key="discover_limit").value, "all")
        self.assertTrue(any(h.value == "Python course" for h in self.app.subheader))
        self.app.switch_page("app_pages/find_opportunities.py").run()
        self.app.button(key="view_imported_opportunities").click().run()
        self.assertTrue(any(h.value == "Python course" for h in self.app.subheader))
        self.factory.assert_called_once()
