"""Atomic, replay-safe reviewed imports persist across store recreation."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from opportunity_hunter.application.ingestion import ImportDecision, ImportReviewError
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from tests.support import FIXTURE_PATH
from tests.support_imports import import_preview

NOW = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
DECISION = ImportDecision(confirmed=True, category=OpportunityType.LEARNING)


class ReviewedImportTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = WebSettings(Path(directory.name) / "import.db", FIXTURE_PATH)
        self.store = WebStore(self.settings)
        self.store.initialize()

    def counts(self):
        with self.store.database.transaction() as connection:
            return tuple(connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
                         for name in ("opportunities", "source_snapshots", "evaluations", "activity_events"))

    def test_import_reload_bookmark_and_repeat_are_persistent_and_idempotent(self) -> None:
        preview = import_preview(requirements=("Requires Python.",))
        first = self.store.import_preview(preview, DECISION, as_of=NOW)
        self.assertTrue(first.changed)
        self.assertEqual(self.counts(), (25, 25, 1, 1))
        self.store.set_saved(first.opportunity.id, saved=True)
        reopened = WebStore(self.settings)
        reopened.initialize()
        result = reopened.import_preview(preview, DECISION, as_of=NOW)
        self.assertFalse(result.changed)
        workspace = reopened.load(as_of=NOW)
        match = next(match for match in workspace.matches if match.opportunity.id == first.opportunity.id)
        self.assertTrue(match.saved)
        self.assertEqual(match.evaluation.status.value, "eligible")
        self.assertIsNotNone(match.fit)
        self.assertEqual(match.opportunity.source_review, first.opportunity.source_review)
        self.assertEqual(self.counts(), (25, 25, 1, 2))
        self.assertFalse(match.opportunity.is_synthetic)

    def test_empty_rules_and_dates_stay_unknown_after_reload(self) -> None:
        result = self.store.import_preview(import_preview(), DECISION, as_of=NOW)
        workspace = WebStore(self.settings).load(as_of=NOW)
        match = next(match for match in workspace.matches if match.opportunity.id == result.opportunity.id)
        self.assertEqual(match.evaluation.status.value, "unknown")
        self.assertEqual(match.evaluation.availability.value, "unknown")

    def test_source_refresh_keeps_snapshot_history_and_rejects_stale_replay(self) -> None:
        old = import_preview(deadlines=("Application: 2026-12-06T23:59:00Z",))
        choice = ImportDecision(confirmed=True, category=OpportunityType.LEARNING,
                                primary_deadline_id="deadline-0")
        first = self.store.import_preview(old, choice, as_of=NOW)
        new = import_preview(deadlines=("Application: 2026-11-29T23:59:00Z",),
                             retrieved_at=old.source.retrieved_at + timedelta(days=1))
        second = self.store.import_preview(new, choice, as_of=NOW)
        self.assertEqual(first.opportunity.id, second.opportunity.id)
        self.assertNotEqual(first.opportunity.source.id, second.opportunity.source.id)
        self.assertEqual(self.counts(), (25, 26, 2, 2))
        with self.store.database.transaction() as connection:
            repository = SQLiteOpportunityRepository(connection)
            self.assertEqual(repository.get_snapshot(first.opportunity.source.id), first.opportunity)
        with self.assertRaisesRegex(ImportReviewError, "newer source"):
            self.store.import_preview(old, choice, as_of=NOW)
        self.assertEqual(self.counts(), (25, 26, 2, 2))

    def test_audit_failure_rolls_back_listing_snapshot_and_evaluation(self) -> None:
        with patch(
            "opportunity_hunter.infrastructure.web_store.SQLiteActivityRepository.save",
            side_effect=RuntimeError("simulated storage failure"),
        ):
            with self.assertRaises(RuntimeError):
                self.store.import_preview(import_preview(), DECISION, as_of=NOW)
        self.assertEqual(self.counts(), (24, 24, 0, 0))

    def test_unapproved_and_unconfirmed_previews_cannot_mutate_catalog(self) -> None:
        preview = import_preview()
        from dataclasses import replace
        bad = replace(preview, source=preview.source.model_copy(update={"url": "https://example.org/unknown"}))
        with self.assertRaises(ImportReviewError):
            self.store.import_preview(bad, DECISION, as_of=NOW)
        with self.assertRaises(ImportReviewError):
            self.store.import_preview(
                preview, ImportDecision(confirmed=False, category=OpportunityType.LEARNING), as_of=NOW,
            )
        self.assertEqual(self.counts(), (24, 24, 0, 0))

    def test_fixture_refresh_keeps_imported_live_listing(self) -> None:
        result = self.store.import_preview(import_preview(), DECISION, as_of=NOW)
        trace = self.store.refresh_catalog(as_of=NOW)
        self.assertEqual(trace.run.status.value, "succeeded")
        workspace = WebStore(self.settings).load(as_of=NOW)
        self.assertEqual(len(workspace.matches), 25)
        self.assertIn(result.opportunity.id, [match.opportunity.id for match in workspace.matches])

    def test_changed_extraction_from_same_source_is_a_distinct_review(self) -> None:
        from dataclasses import replace
        source = import_preview(requirements=("Requires Python.", "Requires SQL."))
        original_item = source.extraction.opportunity
        first_item = original_item.model_copy(update={"requirements": ["Requires Python."]})
        first_preview = replace(source, extraction=replace(source.extraction, opportunity=first_item))
        first = self.store.import_preview(first_preview, DECISION, as_of=NOW)
        second_item = original_item.model_copy(update={"requirements": ["Requires SQL."]})
        second_preview = replace(source, extraction=replace(source.extraction, opportunity=second_item))
        second = self.store.import_preview(second_preview, DECISION, as_of=NOW)
        self.assertTrue(second.changed)
        self.assertNotEqual(first.opportunity.source.id, second.opportunity.source.id)
        self.assertEqual(second.opportunity.criteria[0].expected_value, ("SQL",))
        self.assertEqual(self.counts(), (25, 26, 2, 2))
