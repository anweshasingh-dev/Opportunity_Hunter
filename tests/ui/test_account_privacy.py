"""Sign-in gating, isolated demos, and document sharing consent in the UI."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from pydantic import SecretStr
from streamlit.testing.v1 import AppTest
from opportunity_hunter.infrastructure.config import LLMSettings
from tests.support import PROJECT_ROOT

class AccountPrivacyUITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        environment = patch.dict("os.environ", {"OPPORTUNITY_HUNTER_DB": str(self.root/"ui.db"),
                                               "OPPORTUNITY_HUNTER_AUTH_MODE": "demo"})
        environment.start()
        self.addCleanup(environment.stop)

    def app(self):
        return AppTest.from_file(PROJECT_ROOT/"streamlit_app.py", default_timeout=20).run()

    def test_oidc_mode_requires_login_before_creating_any_database(self):
        with patch.dict("os.environ", {"OPPORTUNITY_HUNTER_AUTH_MODE": "oidc"}):
            app = self.app()
            self.assertFalse(app.exception)
            self.assertTrue(any("Sign in" in title.value for title in app.title))
            self.assertFalse(list(self.root.rglob("*.db")))

    def test_anonymous_demo_sessions_do_not_share_saved_data(self):
        first, second = self.app(), self.app()
        first.button(key="discover_save_internship-eligible").click().run()
        self.assertFalse(first.exception)
        second.switch_page("app_pages/saved.py").run()
        self.assertFalse(second.exception)
        self.assertNotIn("saved_view_internship-eligible", [button.key for button in second.button])
        self.assertNotEqual(first.session_state["_workspace_owner"], second.session_state["_workspace_owner"])

    def test_gemini_preview_requires_consent_and_changed_text_resets_it(self):
        with patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
                   return_value=LLMSettings(api_key=SecretStr("test-key"))):
            with patch("opportunity_hunter.infrastructure.document_llm.genai.Client") as client:
                app = self.app()
                app.switch_page("app_pages/documents.py").run()
                app.file_uploader(key="document_upload").upload("private-name.txt",
                    b"Skills: Python\nEmail: applicant@example.org", "text/plain").run()
                app.button(key="document_extract").click().run()
                client.assert_not_called()
                app.radio(key="document_processing_mode").set_value("Gemini").run()
                app.button(key="document_prepare_share").click().run()
                self.assertFalse(app.exception)
                client.assert_not_called()
                self.assertTrue(app.button(key="document_send_gemini").disabled)
                checkbox = next(item for item in app.checkbox if item.key.startswith("document_ai_consent_"))
                checkbox.check().run()
                self.assertFalse(app.button(key="document_send_gemini").disabled)
                editor = next(item for item in app.text_area if item.key.startswith("document_share_text_"))
                editor.set_value("Skills: SQL").run()
                self.assertTrue(app.button(key="document_send_gemini").disabled)
                client.assert_not_called()

    def test_successful_attempt_requires_a_new_checkbox_approval(self):
        with patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
                   return_value=LLMSettings(api_key=SecretStr("test-key"))):
            with patch("opportunity_hunter.infrastructure.document_llm.genai.Client") as client:
                app = self.app()
                app.switch_page("app_pages/documents.py").run()
                app.file_uploader(key="document_upload").upload("resume.txt",
                    b"Skills: Python", "text/plain").run()
                app.radio(key="document_processing_mode").set_value("Gemini").run()
                app.button(key="document_prepare_share").click().run()
                next(item for item in app.checkbox if item.key.startswith("document_ai_consent_")).check().run()
                app.button(key="document_send_gemini").click().run()
                self.assertFalse(app.exception)
                self.assertEqual(client.call_count, 1)
                self.assertTrue(app.button(key="document_send_gemini").disabled)
                next(item for item in app.checkbox if item.key.startswith("document_ai_consent_")).check().run()
                app.button(key="document_send_gemini").click().run()
                self.assertFalse(app.exception)
                self.assertEqual(client.call_count, 2)

    def test_switching_verified_identity_clears_document_and_profile_drafts(self):
        from datetime import datetime, timezone
        class VerifiedClaims(dict):
            def to_dict(self):
                return dict(self)
        def claims(name):
            return VerifiedClaims(is_logged_in=True, iss="https://identity.example.org", sub=name,
                name=name, exp=datetime.now(timezone.utc).timestamp()+3600)
        with patch.dict("os.environ", {"OPPORTUNITY_HUNTER_AUTH_MODE": "oidc"}):
            with patch("streamlit.user", claims("Alice")):
                app = self.app()
                app.switch_page("app_pages/profile.py").run()
                self.assertFalse(app.exception)
                alice_key = app.session_state["_workspace_owner"]
                app.session_state["document_bundle"] = "Alice private text"
                app.text_input(key="profile_name").set_value("Alice unsaved edit").run()
            with patch("streamlit.user", claims("Bob")):
                app.run()
                self.assertFalse(app.exception)
                self.assertNotEqual(alice_key, app.session_state["_workspace_owner"])
                self.assertNotIn("document_bundle", app.session_state)
                self.assertEqual(app.text_input(key="profile_name").value, "Bob")
