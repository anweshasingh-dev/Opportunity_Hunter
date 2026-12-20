"""Browser workflows for email review and approval-gated reminders."""

from datetime import date, time, datetime
from tests.support_verification import verified_email_source
import tempfile
import unittest
from tests.support_identity import TEST_ACCOUNT
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from opportunity_hunter.infrastructure.config import LLMSettings
from tests.support import FIXTURE_PATH, PROJECT_ROOT

BODY = """The Example Foundation scholarship supports public-interest technology students.

Applicants must be currently enrolled students.
Application deadline: 2026-12-15T23:59:00+05:30
Apply at https://developers.google.com/machine-learning/crash-course
"""


class FixedReminderClock(datetime):
    @classmethod
    def now(cls, tz=None):
        instant = datetime.fromisoformat("2026-11-28T15:00:00+00:00")
        return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)


class ReviewedWorkflowUITests(unittest.TestCase):
    def setUp(self) -> None:
        identity = patch("opportunity_hunter.presentation.auth.require_identity", return_value=TEST_ACCOUNT)
        identity.start()
        self.addCleanup(identity.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        environment = patch.dict("os.environ", {
            "OPPORTUNITY_HUNTER_DB": str(Path(self.directory.name) / "ui.db"),
            "OPPORTUNITY_HUNTER_FIXTURES": str(FIXTURE_PATH),
            "N8N_WEBHOOK_URL": "",
            "N8N_WEBHOOK_SECRET": "",
        })
        environment.start()
        self.addCleanup(environment.stop)
        llm_patch = patch(
            "opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
            return_value=LLMSettings(),
        )
        llm_patch.start()
        self.addCleanup(llm_patch.stop)
        self.app = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=20).run()
        self.assertFalse(self.app.exception)

    def test_paste_email_review_import_and_visible_activity(self) -> None:
        self.app.text_input(key="discover_query").set_value("does not match").run()
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.switch_page("app_pages/email_import.py").run()
        self.assertFalse(self.app.exception)
        self.app.text_input(key="email_paste_subject").set_value(
            "Example Foundation scholarship",
        )
        self.app.text_input(key="email_paste_sender").set_value(
            "Example Foundation <grants@example.org>",
        )
        self.app.date_input(key="email_paste_date").set_value(date(2026, 11, 30))
        self.app.time_input(key="email_paste_time").set_value(time(10, 0))
        self.app.selectbox(key="email_paste_tz").select("IST (+05:30)")
        self.app.text_area(key="email_paste_body").set_value(BODY)
        self.app.button(key="email_paste_submit").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Email details to review" in item.value for item in self.app.subheader))
        self.assertTrue(any("Applicants must be currently enrolled students." in item.value for item in self.app.text))

        verify_key = next(item.key for item in self.app.button if item.key and item.key.startswith("email_verify_"))
        with patch(
            "opportunity_hunter.infrastructure.public_source.OfficialPageReader.fetch_url",
            return_value=verified_email_source(self.app.session_state["email_source"]),
        ) as fetch:
            self.app.button(key=verify_key).click().run()
        fetch.assert_called_once()
        confirm_key = next(
            item.key for item in self.app.checkbox if item.key and item.key.startswith("email_confirm_")
        )
        import_key = next(
            item.key for item in self.app.button
            if item.key and item.key.startswith("email_import_")
        )
        self.app.checkbox(key=confirm_key).check().run()
        self.app.button(key=import_key).click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Reviewed email imported into Discover" in item.value for item in self.app.success
        ))
        self.assertEqual(self.app.session_state["discover_view"], "imported")
        self.assertEqual(self.app.session_state["discover_query"], "")
        self.assertEqual(self.app.session_state["discover_categories"], [])

        self.app.switch_page("app_pages/discover.py").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Example Foundation scholarship" in item.value for item in self.app.header
        ))

        fresh_app = AppTest.from_file(
            PROJECT_ROOT / "streamlit_app.py", default_timeout=20,
        ).run()
        fresh_app.segmented_control(key="discover_view").set_value("imported").run()
        self.assertFalse(fresh_app.exception)
        self.assertTrue(any(
            "Example Foundation scholarship" in item.value for item in fresh_app.subheader
        ))

        self.app.switch_page("app_pages/activity.py").run()
        self.assertTrue(any("Email opportunity imported" in item.value for item in self.app.markdown))

    def test_document_extraction_requires_confirmation_before_saving(self) -> None:
        self.app.switch_page("app_pages/documents.py").run()
        self.assertFalse(self.app.exception)
        self.app.file_uploader(key="document_upload").upload(
            "resume.txt",
            (
                "Country: India\n"
                "Skills: Python, SQL\n"
                "Education: Bachelor of Technology\n"
                "Field of study: Computer Science\n"
                "Graduation: Expected 2027\n"
                "Work authorization: India\n"
                "Currently a student.\n"
            ).encode("utf-8"),
            "text/plain",
        ).run()
        self.app.button(key="document_extract").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Document read. Review the supporting quotes" in item.value
            for item in self.app.success
        ))
        self.assertTrue(any("Country: India" in item.value for item in self.app.text))
        self.assertFalse(self.app.checkbox(key="document_confirm").value)
        self.app.checkbox(key="document_confirm").check().run()
        self.app.button(key="document_save").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Saved document evidence in profile version" in item.value
            for item in self.app.success
        ))

    def test_multi_document_upload_generates_editable_profile_and_preferences(self) -> None:
        self.app.switch_page("app_pages/documents.py").run()
        self.assertFalse(self.app.exception)
        uploader = self.app.file_uploader(key="document_upload")
        uploader.upload(
            "resume.txt",
            (
                "Meera Nair\n"
                "Country: India\n"
                "EDUCATION\n"
                "Bachelor of Technology in Computer Science\n"
                "Expected 2027\n\n"
                "SKILLS\n"
                "Python, FastAPI, SQL\n"
            ).encode("utf-8"),
            "text/plain",
        )
        uploader.upload(
            "goals.txt",
            (
                "Objective: Seeking internships first.\n"
                "Remote preferred. 15-20 hours per week. Lower meeting load.\n"
            ).encode("utf-8"),
            "text/plain",
        ).run()
        self.app.button(key="document_extract").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_input(key="doc_profile_name").value, "Meera Nair")
        self.assertTrue(self.app.checkbox(key="doc_pref_include").value)
        self.assertEqual(self.app.selectbox(key="doc_pref_mode").value, "remote")

        # User edits a generated value before saving.
        self.app.text_input(key="doc_profile_name").set_value("Meera N. Nair").run()
        self.app.checkbox(key="document_confirm").check().run()
        self.app.button(key="document_save").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Saved document evidence in profile version" in item.value
            for item in self.app.success
        ))

        self.app.switch_page("app_pages/profile.py").run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_input(key="profile_name").value, "Meera N. Nair")
        self.assertEqual(self.app.text_input(key="profile_country").value, "India")

        self.app.switch_page("app_pages/preferences.py").run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.selectbox(key="pref_mode_widget").value, "remote")
        self.assertEqual(self.app.number_input(key="pref_min_widget").value, 15)
        self.assertEqual(self.app.number_input(key="pref_max_widget").value, 20)

    def test_document_receipt_buttons_open_their_destination_pages(self) -> None:
        destinations = (
            ("doc_goto_profile", "profile_name"),
            ("doc_goto_preferences", "preference_notes"),
            ("doc_goto_discover", "discover_query"),
        )

        for button_key, destination_widget_key in destinations:
            with self.subTest(button=button_key):
                self.app.session_state["document_saved_receipt"] = True
                self.app.switch_page("app_pages/documents.py").run()
                self.assertFalse(self.app.exception)

                self.app.button(key=button_key).click().run()

                self.assertFalse(self.app.exception)
                self.app.get_by_key(destination_widget_key)
                self.assertIsNone(
                    self.app.session_state.get("document_saved_receipt"),
                )

    def test_special_notes_become_confirmed_preferences_separate_from_eligibility(self) -> None:
        self.app.switch_page("app_pages/preferences.py").run()
        self.assertFalse(self.app.exception)
        self.app.text_area(key="preference_notes").set_value(
            "Jobs first. Remote preferred. 14-21 hours per week. Lower meeting load.",
        )
        self.app.button(key="preference_parse").click().run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.checkbox(key="pref_confirm").value)
        self.assertEqual(
            list(self.app.multiselect(key="pref_priority_widget").value), ["job"],
        )
        self.assertEqual(self.app.selectbox(key="pref_mode_widget").value, "remote")
        self.assertEqual(self.app.number_input(key="pref_min_widget").value, 14)
        self.assertEqual(self.app.number_input(key="pref_max_widget").value, 21)

        self.app.checkbox(key="pref_confirm").check().run()
        self.app.button(key="pref_save").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Preference version 1 saved" in item.value for item in self.app.success
        ))
        self.assertTrue(any(
            "Saved preference guidance" in item.value for item in self.app.subheader
        ))

        self.app.switch_page("app_pages/discover.py").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Preference guidance:" in item.value for item in self.app.caption
        ))
        self.assertTrue(any(
            "Not eligibility" in item.value for item in self.app.caption
        ))

    @patch("datetime.datetime", FixedReminderClock)
    def test_reminder_is_local_until_explicit_approval(self) -> None:
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.button(key="discover_save_internship-eligible").click().run()
        self.app.switch_page("app_pages/saved.py").run()
        self.app.button(key="saved_start_internship-eligible").click().run()
        self.app.switch_page("app_pages/applications.py").run()
        propose_key = next(
            item.key for item in self.app.button
            if item.key and item.key.startswith("application_propose_")
        )
        self.app.button(key=propose_key).click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Reminder proposal prepared" in item.value for item in self.app.success))
        send_key = next(
            item.key for item in self.app.checkbox
            if item.key and item.key.startswith("reminder_send_")
        )
        self.assertTrue(self.app.checkbox(key=send_key).disabled)
        approve_key = next(
            item.key for item in self.app.button
            if item.key and item.key.startswith("reminder_approve_")
        )
        self.app.button(key=approve_key).click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(
            "Reminder approved locally. Nothing was sent externally." in item.value
            for item in self.app.success
        ))
        self.app.switch_page("app_pages/activity.py").run()
        self.assertTrue(any("Reminder approved locally" in item.value for item in self.app.markdown))
