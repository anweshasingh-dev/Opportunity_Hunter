"""Preview rendering, explicit calls, missing keys and preserved failure state."""

import tempfile
import unittest
from tests.support_identity import TEST_ACCOUNT
from pathlib import Path
from unittest.mock import Mock, patch

from pydantic import SecretStr
from streamlit.testing.v1 import AppTest

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.domain.models.extraction import LivePreview
from opportunity_hunter.infrastructure.config import LLMSettings
from tests.support import PROJECT_ROOT
from tests.unit.test_extraction import sample_extraction, sample_source


class LiveSourceUITests(unittest.TestCase):
    def setUp(self) -> None:
        identity = patch("opportunity_hunter.presentation.auth.require_identity", return_value=TEST_ACCOUNT)
        identity.start()
        self.addCleanup(identity.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict("os.environ", {"OPPORTUNITY_HUNTER_DB": str(Path(directory.name) / "preview.db")})
        env.start()
        self.addCleanup(env.stop)
        settings = patch(
            "opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
            return_value=LLMSettings(api_key=SecretStr("test-ui-key")),
        )
        settings.start()
        self.addCleanup(settings.stop)
        self.factory_patch = patch("opportunity_hunter.infrastructure.live.build_live_service")
        self.factory = self.factory_patch.start()
        self.addCleanup(self.factory_patch.stop)
        self.service = Mock()
        self.service.preview.return_value = LivePreview(sample_source(), sample_extraction())
        self.factory.return_value = self.service
        self.app = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        self.app.switch_page("app_pages/live_sources.py").run()
        self.assertFalse(self.app.exception)

    def test_only_explicit_click_calls_provider_and_reruns_keep_result(self) -> None:
        self.factory.assert_not_called()
        self.app.button(key="live_extract").click().run()
        self.assertFalse(self.app.exception)
        self.service.preview.assert_called_once_with("google-ml-crash-course")
        self.assertTrue(any("Page checked. Review the details below" in item.value for item in self.app.success))
        self.assertTrue(any("Machine Learning Crash Course" in item.value for item in self.app.text))
        self.assertTrue(any("No deadline was extracted" in item.value for item in self.app.info))
        self.app.run()
        self.service.preview.assert_called_once()
        self.app.switch_page("app_pages/discover.py").run()
        self.app.switch_page("app_pages/live_sources.py").run()
        self.service.preview.assert_called_once()

    def test_failure_preserves_previous_preview_and_catalog(self) -> None:
        self.app.button(key="live_extract").click().run()
        self.service.preview.side_effect = ExtractionError("Gemini quota is exhausted.")
        self.app.button(key="live_extract").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("quota is exhausted" in item.value for item in self.app.error))
        self.assertTrue(any("Machine Learning Crash Course" in item.value for item in self.app.text))
        self.app.switch_page("app_pages/discover.py").run()
        self.assertEqual(sum(int(metric.value) for metric in self.app.metric[:4]), 24)

    def test_missing_key_disables_request_without_blocking_offline_app(self) -> None:
        with patch(
            "opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
            return_value=LLMSettings(),
        ):
            self.app.run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.button(key="live_extract").disabled)
        self.factory.assert_not_called()

    def test_review_confirmation_import_detail_and_bookmark_survive_new_session(self) -> None:
        from opportunity_hunter.presentation.components.import_review import review_key
        from opportunity_hunter.application.ingestion import ImportDecision, reviewed_opportunity
        from opportunity_hunter.domain.models.opportunity import OpportunityType
        from datetime import datetime, timezone
        preview = self.service.preview.return_value
        suffix = review_key(preview)
        self.app.button(key="live_extract").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.button(key=f"import_submit_{suffix}").disabled)
        self.app.checkbox(key=f"import_confirm_{suffix}").check().run()
        self.app.button(key=f"import_submit_{suffix}").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Imported into Discover" in item.value for item in self.app.success))
        self.service.preview.assert_called_once()
        expected = reviewed_opportunity(
            preview, ImportDecision(confirmed=True, category=OpportunityType.LEARNING),
            now=datetime.now(timezone.utc),
        )
        self.app.switch_page("app_pages/discover.py").run()
        self.assertTrue(any("Machine Learning Crash Course" in item.value for item in self.app.header))
        self.assertTrue(any("Reviewed locally:" in item.value for item in self.app.caption))
        self.app.button(key=f"discover_detail_save_{expected.id}").click().run()
        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        self.assertFalse(fresh.exception)
        self.assertEqual(sum(int(metric.value) for metric in fresh.metric[:4]), 25)
        fresh.switch_page("app_pages/saved.py").run()
        self.assertIn(f"saved_view_{expected.id}", [button.key for button in fresh.button])
        fresh.switch_page("app_pages/activity.py").run()
        self.assertTrue(any("Live opportunity imported" in item.value for item in fresh.markdown))

    def test_repeat_import_is_idempotent_without_another_provider_call(self) -> None:
        from opportunity_hunter.presentation.components.import_review import review_key
        suffix = review_key(self.service.preview.return_value)
        self.app.button(key="live_extract").click().run()
        self.app.checkbox(key=f"import_confirm_{suffix}").check().run()
        self.app.button(key=f"import_submit_{suffix}").click().run()
        self.app.button(key=f"import_submit_{suffix}").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("already imported" in item.value for item in self.app.info))
        self.service.preview.assert_called_once()

    def test_new_preview_requires_its_own_confirmation(self) -> None:
        from dataclasses import replace
        from opportunity_hunter.presentation.components.import_review import review_key
        old = self.service.preview.return_value
        self.app.button(key="live_extract").click().run()
        self.app.checkbox(key=f"import_confirm_{review_key(old)}").check().run()
        new = replace(old, source=old.source.model_copy(update={"id": "another-retrieval"}))
        self.service.preview.return_value = new
        self.app.button(key="live_extract").click().run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.checkbox(key=f"import_confirm_{review_key(new)}").value)
        self.assertTrue(self.app.button(key=f"import_submit_{review_key(new)}").disabled)

    def test_conference_primary_deadline_is_an_explicit_review_choice(self) -> None:
        from tests.support_imports import import_preview
        from opportunity_hunter.presentation.components.import_review import review_key
        preview = import_preview(deadlines=(
            "Paper submission: 2026-11-01T23:59:00Z",
            "Registration: 2026-12-15T23:59:00Z",
        ))
        self.service.preview.return_value = preview
        suffix = review_key(preview)
        self.app.button(key="live_extract").click().run()
        self.assertIsNone(self.app.selectbox(key=f"import_primary_{suffix}").value)
        self.app.selectbox(key=f"import_category_{suffix}").select("research_conference").run()
        self.app.selectbox(key=f"import_primary_{suffix}").select("deadline-1").run()
        self.app.checkbox(key=f"import_confirm_{suffix}").check().run()
        self.app.button(key=f"import_submit_{suffix}").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Imported into Discover" in item.value for item in self.app.success))
        self.app.switch_page("app_pages/discover.py").run()
        self.assertTrue(any("Research conferences" in item.value for item in self.app.caption))
        dates = next(table.value for table in self.app.table
                     if "Used for this listing" in table.value.columns)
        self.assertEqual(
            dates.loc[dates["Used for this listing"] == "Yes", "Purpose"].tolist(), ["Registration"],
        )

    def test_reviewed_preview_can_import_after_key_is_removed(self) -> None:
        from opportunity_hunter.presentation.components.import_review import review_key
        suffix = review_key(self.service.preview.return_value)
        self.app.button(key="live_extract").click().run()
        with patch(
            "opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
            return_value=LLMSettings(),
        ):
            self.app.checkbox(key=f"import_confirm_{suffix}").check().run()
            self.assertTrue(self.app.button(key="live_extract").disabled)
            self.app.button(key=f"import_submit_{suffix}").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Imported into Discover" in item.value for item in self.app.success))
        self.service.preview.assert_called_once()
