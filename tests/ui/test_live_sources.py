"""Preview rendering, explicit calls, missing keys and preserved failure state."""

import tempfile
import unittest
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
        self.assertTrue(any("All returned evidence" in item.value for item in self.app.success))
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
        self.assertEqual(self.app.metric[0].value, "24")

    def test_missing_key_disables_request_without_blocking_offline_app(self) -> None:
        with patch(
            "opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
            return_value=LLMSettings(),
        ):
            self.app.run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.button(key="live_extract").disabled)
        self.factory.assert_not_called()
