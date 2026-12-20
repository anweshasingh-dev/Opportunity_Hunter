"""Actual page and widget workflows, isolated from user databases."""

import tempfile
import unittest
from tests.support_identity import TEST_ACCOUNT
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from tests.support import FIXTURE_PATH, PROJECT_ROOT


class AppTests(unittest.TestCase):
    def setUp(self) -> None:
        identity = patch("opportunity_hunter.presentation.auth.require_identity", return_value=TEST_ACCOUNT)
        identity.start()
        self.addCleanup(identity.stop)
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

    def test_recommendation_lanes_separate_actionable_and_non_actionable_matches(self) -> None:
        headings = [item.value for item in self.app.subheader]
        self.assertIn("Eligible and open (9)", headings)
        self.assertIn("Needs review (7)", headings)
        self.assertIn("Closed or stale (1)", headings)
        self.assertIn("Ineligible (7)", headings)

        self.app.selectbox(key="discover_limit").select("all").run()
        view_keys = [
            button.key for button in self.app.button
            if button.key and button.key.startswith("discover_view_")
        ]
        self.assertLess(
            view_keys.index("discover_view_scholarship-eligible"),
            view_keys.index("discover_view_scholarship-income"),
        )
        self.assertLess(
            view_keys.index("discover_view_scholarship-income"),
            view_keys.index("discover_view_hackathon-expired"),
        )
        self.assertLess(
            view_keys.index("discover_view_hackathon-expired"),
            view_keys.index("discover_view_scholarship-country"),
        )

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

    def test_start_application_and_complete_checklist_item(self) -> None:
        from opportunity_hunter.domain.models.application import ChecklistItemState

        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.button(key="discover_save_internship-eligible").click().run()
        self.app.switch_page("app_pages/saved.py").run()
        self.app.button(key="saved_start_internship-eligible").click().run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any("Plan your application" in item.value for item in self.app.title))
        self.assertNotIn("application_selector", [item.key for item in self.app.selectbox])
        self.assertEqual(
            self.app.button(key="application_save_checklist").label,
            "Save progress",
        )
        # Make Applications the AppTest page before testing its rerun-based form workflow.
        self.app.switch_page("app_pages/applications.py").run()
        control = next(
            item for item in self.app.segmented_control
            if item.key and item.key.startswith("checklist_state_") and not item.disabled
        )
        control.set_value(ChecklistItemState.COMPLETED)
        self.app.button(key="application_save_checklist").click().run()
        self.assertFalse(self.app.exception)
        # AppTest returns to the prior scripted page after an explicit switch-page rerun.
        self.app.switch_page("app_pages/applications.py").run()
        self.assertTrue(any(
            item.key and item.key.startswith("checklist_state_")
            and item.value == ChecklistItemState.COMPLETED
            for item in self.app.segmented_control
        ))

        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.switch_page("app_pages/applications.py").run()
        self.assertFalse(fresh.exception)
        self.assertTrue(any(
            item.key and item.key.startswith("checklist_state_")
            and item.value == ChecklistItemState.COMPLETED
            for item in fresh.segmented_control
        ))

    def test_create_and_approve_verified_application_draft(self) -> None:
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.button(key="discover_save_internship-eligible").click().run()
        self.app.switch_page("app_pages/saved.py").run()
        self.app.button(key="saved_start_internship-eligible").click().run()
        self.app.switch_page("app_pages/applications.py").run()
        self.assertIn(
            "Deadline & reminders",
            [item.value for item in self.app.subheader],
        )
        self.assertIn(
            "Write your application draft",
            [item.value for item in self.app.subheader],
        )
        self.assertEqual(
            self.app.button(key="application_create_draft").label,
            "Create my first draft",
        )
        self.assertTrue(any(
            item.key and item.key.startswith("application_reminder_lead_")
            for item in self.app.segmented_control
        ))
        self.app.button(key="application_create_draft").click().run()
        self.app.switch_page("app_pages/applications.py").run()
        self.assertFalse(self.app.exception)
        self.assertTrue(self.app.text_area)
        self.assertTrue(all(not item.disabled for item in self.app.text_area))
        self.assertEqual(
            self.app.button(key="application_save_draft_revision").label,
            "Save as a new version",
        )
        self.assertTrue(
            self.app.button(key="application_save_draft_revision").disabled,
        )
        first_text = self.app.text_area[0]
        first_text.set_value((first_text.value or "") + " I am interested in this role.").run()
        self.assertTrue(self.app.button(key="application_approve_draft").disabled)
        self.app.button(key="application_save_draft_revision").click().run()
        self.app.switch_page("app_pages/applications.py").run()
        self.assertTrue(self.app.button(key="application_approve_draft").disabled)
        self.app.checkbox(key=next(item.key for item in self.app.checkbox if item.key and item.key.startswith("application_review_edits_"))).check().run()
        self.assertTrue(self.app.button(key="application_approve_draft").disabled)
        self.app.button(key="application_restore_template").click().run()
        self.assertFalse(self.app.exception)
        self.assertFalse(self.app.button(key="application_approve_draft").disabled)
        self.app.button(key="application_approve_draft").click().run()

        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.switch_page("app_pages/applications.py").run()
        self.assertFalse(fresh.exception)
        self.assertTrue(fresh.button(key="application_approve_draft").disabled)
        fresh.switch_page("app_pages/activity.py").run()
        self.assertTrue(any("Application draft approved" in item.value for item in fresh.markdown))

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

    def test_imported_and_saved_views_reveal_records_hidden_by_old_filters(self) -> None:
        from datetime import datetime, timezone
        from opportunity_hunter.application.ingestion import ImportDecision
        from opportunity_hunter.domain.models.opportunity import OpportunityType
        from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
        from tests.support_imports import import_preview

        store = WebStore(WebSettings.from_environment(), account=TEST_ACCOUNT)
        imported = store.import_preview(
            import_preview(), ImportDecision(confirmed=True, category=OpportunityType.LEARNING),
            as_of=datetime.now(timezone.utc),
        ).opportunity
        self.app.run()
        self.app.multiselect(key="discover_categories").set_value(["internship"]).run()
        self.app.selectbox(key="discover_eligibility").select("eligible").run()
        self.app.text_input(key="discover_query").set_value("no-such-listing").run()
        self.assertNotIn(f"discover_view_{imported.id}", [b.key for b in self.app.button])

        self.app.segmented_control(key="discover_view").set_value("imported").run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.app.text_input(key="discover_query").value, "")
        self.assertEqual(self.app.multiselect(key="discover_categories").value, [])
        self.assertEqual(self.app.selectbox(key="discover_eligibility").value, "all")
        self.assertIn(f"discover_view_{imported.id}", [b.key for b in self.app.button])
        self.assertNotIn("discover_view_internship-eligible", [b.key for b in self.app.button])
        self.app.button(key=f"discover_save_{imported.id}").click().run()
        self.app.text_input(key="discover_query").set_value("hidden-by-old-search").run()
        self.app.segmented_control(key="discover_view").set_value("saved").run()
        self.assertFalse(self.app.exception)
        self.assertIn(f"discover_view_{imported.id}", [b.key for b in self.app.button])
        self.app.switch_page("app_pages/saved.py").run()
        self.assertIn(f"saved_view_{imported.id}", [b.key for b in self.app.button])

        fresh = AppTest.from_file(PROJECT_ROOT / "streamlit_app.py", default_timeout=15).run()
        fresh.segmented_control(key="discover_view").set_value("imported").run()
        self.assertIn(f"discover_view_{imported.id}", [b.key for b in fresh.button])
        fresh.segmented_control(key="discover_view").set_value("saved").run()
        self.assertIn(f"discover_view_{imported.id}", [b.key for b in fresh.button])

    def test_show_all_reaches_imported_record_beyond_twentyfour(self) -> None:
        from dataclasses import replace
        from datetime import datetime, timezone
        from opportunity_hunter.application.ingestion import ImportDecision
        from opportunity_hunter.domain.models.extraction import EvidenceValue
        from opportunity_hunter.domain.models.opportunity import OpportunityType
        from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
        from tests.support_imports import import_preview

        preview = import_preview(requirements=("Applicants must reside in Canada.",))
        title = "ZZZ imported course"
        preview = replace(
            preview,
            source=preview.source.model_copy(update={"text": preview.source.text + "\n" + title}),
            extraction=replace(preview.extraction, opportunity=preview.extraction.opportunity.model_copy(update={
                "title": EvidenceValue(value=title, quote=title),
            })),
        )
        store = WebStore(WebSettings.from_environment(), account=TEST_ACCOUNT)
        imported = store.import_preview(
            preview, ImportDecision(confirmed=True, category=OpportunityType.LEARNING),
            as_of=datetime.now(timezone.utc),
        ).opportunity
        self.app.run()
        self.app.selectbox(key="discover_sort").select("title").run()
        self.app.selectbox(key="discover_limit").select(6).run()
        self.assertNotIn(f"discover_view_{imported.id}", [b.key for b in self.app.button])
        self.assertTrue(any("More matches are saved" in item.value for item in self.app.info))
        self.app.selectbox(key="discover_limit").select("all").run()
        self.assertFalse(self.app.exception)
        self.assertIn(f"discover_view_{imported.id}", [b.key for b in self.app.button])
        self.assertTrue(any("Showing 25 of 25" in item.value for item in self.app.caption))
        self.app.text_input(key="discover_query").set_value("no-such-listing").run()
        self.app.button(key="discover_clear_filters").click().run()
        self.assertIn(f"discover_view_{imported.id}", [b.key for b in self.app.button])
