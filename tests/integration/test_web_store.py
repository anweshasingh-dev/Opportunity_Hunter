"""User workflows persist independently of Streamlit sessions."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from opportunity_hunter.domain.models.profile import ProfileField
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from tests.support import FIXTURE_PATH, expectations


class WebStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings = WebSettings(Path(self.directory.name) / "web.db", FIXTURE_PATH)
        self.store = WebStore(self.settings)
        self.store.initialize()
        self.as_of = datetime.fromisoformat(expectations()["as_of"])

    def test_browsing_adds_no_activity_or_persisted_evaluations(self) -> None:
        for _ in range(2):
            workspace = self.store.load(as_of=self.as_of)
            self.assertEqual(len(workspace.matches), 24)
            self.assertFalse(workspace.activity)
        with self.store.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0], 0)

    def test_bookmarks_survive_new_store_and_removal_is_idempotent(self) -> None:
        self.store.set_saved("internship-eligible", saved=True)
        self.store.set_saved("internship-eligible", saved=True)
        reopened = WebStore(self.settings)
        reopened.initialize()
        workspace = reopened.load(as_of=self.as_of)
        self.assertEqual(sum(item.saved for item in workspace.matches), 1)
        self.assertEqual(len(workspace.activity), 1)
        reopened.set_saved("internship-eligible", saved=False)
        reopened.set_saved("internship-eligible", saved=False)
        workspace = self.store.load(as_of=self.as_of)
        self.assertFalse(any(item.saved for item in workspace.matches))
        self.assertEqual(len(workspace.activity), 2)

    def test_profile_update_changes_matches_without_rewriting_history(self) -> None:
        profile = self.store.load(as_of=self.as_of).profile
        updated = self.store.update_profile(
            expected_version=profile.version, display_name="Edited demo", goals=profile.goals,
            values={ProfileField.COUNTRY: "Canada"}, confirm_changed_facts=True, as_of=self.as_of,
        )
        self.assertEqual(updated.version, 2)
        workspace = WebStore(self.settings).load(as_of=self.as_of)
        result = next(item for item in workspace.matches if item.opportunity.id == "scholarship-country")
        self.assertEqual(result.evaluation.status.value, "eligible")
        with self.store.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM profile_versions").fetchone()[0], 2)
        with self.assertRaisesRegex(ValueError, "another session"):
            self.store.update_profile(
                expected_version=1, display_name="Stale edit", goals=profile.goals,
                values={}, confirm_changed_facts=True, as_of=self.as_of,
            )

    def test_profile_goal_update_recalculates_fit_without_persisting_a_score(self) -> None:
        workspace = self.store.load(as_of=self.as_of)
        before = next(
            item for item in workspace.matches if item.opportunity.id == "internship-eligible"
        )
        assert before.fit is not None
        self.store.update_profile(
            expected_version=workspace.profile.version,
            display_name=workspace.profile.display_name,
            goals=tuple(goal for goal in workspace.profile.goals if goal != "internships"),
            values={},
            confirm_changed_facts=True,
            as_of=self.as_of,
        )
        after = next(
            item for item in self.store.load(as_of=self.as_of).matches
            if item.opportunity.id == "internship-eligible"
        )
        assert after.fit is not None
        self.assertEqual(before.fit.total - after.fit.total, 25)
        with self.store.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0], 0)

    def test_changed_unconfirmed_fact_is_unknown_until_confirmed(self) -> None:
        profile = self.store.load(as_of=self.as_of).profile
        updated = self.store.update_profile(
            expected_version=profile.version, display_name=profile.display_name, goals=profile.goals,
            values={ProfileField.MARKS_PERCENTAGE: 85.0},
            confirm_changed_facts=False, as_of=self.as_of,
        )
        workspace = self.store.load(as_of=self.as_of)
        result = next(item for item in workspace.matches if item.opportunity.id == "scholarship-eligible")
        self.assertEqual(result.evaluation.status.value, "unknown")
        self.store.update_profile(
            expected_version=updated.version, display_name=updated.display_name, goals=updated.goals,
            values={ProfileField.MARKS_PERCENTAGE: 85.0},
            confirm_changed_facts=True, as_of=self.as_of,
        )
        workspace = self.store.load(as_of=self.as_of)
        result = next(item for item in workspace.matches if item.opportunity.id == "scholarship-eligible")
        self.assertEqual(result.evaluation.status.value, "eligible")

    def test_record_checks_persists_auditable_run(self) -> None:
        self.assertEqual(self.store.record_checks(as_of=self.as_of), 24)
        workspace = self.store.load(as_of=self.as_of)
        self.assertEqual(workspace.activity[0].kind.value, "eligibility_checked")
        with self.store.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0], 24)
