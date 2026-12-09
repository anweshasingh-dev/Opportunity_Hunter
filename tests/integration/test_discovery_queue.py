"""Completed discovery runs persist separately from reviewed catalog records."""

import tempfile
import unittest
from pathlib import Path

from opportunity_hunter.application.ingestion import ImportDecision
from opportunity_hunter.domain.models.discovery import DiscoveryRequest
from opportunity_hunter.domain.models.opportunity import OpportunityType as Kind
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from tests.support import FIXTURE_PATH
from tests.support_discovery import FakeExtractor, NOW, fake_coordinator


class DiscoveryQueueTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = WebSettings(Path(directory.name)/"queue.db",FIXTURE_PATH)
        self.store = WebStore(self.settings)
        self.store.initialize()
        self.request = DiscoveryRequest(categories=(Kind.LEARNING,))

    def test_queue_and_trace_survive_reload_without_importing_catalog(self):
        result = self.store.run_live_discovery(self.request,fake_coordinator())
        self.assertEqual(len(result.candidates),2)
        reopened = WebStore(self.settings)
        self.assertEqual(len(reopened.discovery_candidates()),2)
        workspace = reopened.load(as_of=NOW)
        self.assertEqual(len(workspace.matches),24)
        self.assertEqual(workspace.agent_runs[0].run.id,result.trace.run.id)

    def test_repeat_run_skips_unchanged_pages_and_import_removes_pending_source(self):
        self.store.run_live_discovery(self.request,fake_coordinator())
        extractor = FakeExtractor()
        self.store.run_live_discovery(self.request,fake_coordinator(extractor=extractor))
        self.assertFalse(extractor.calls)
        self.assertEqual(len(self.store.discovery_candidates()),2)
        candidate = self.store.discovery_candidates()[0]
        self.store.import_preview(
            candidate.preview,ImportDecision(confirmed=True,category=Kind.LEARNING),as_of=NOW,
        )
        self.assertEqual(len(self.store.discovery_candidates()),1)
        self.assertEqual(len(self.store.load(as_of=NOW).matches),25)

    def test_dismissed_source_is_not_requeued_until_content_changes(self):
        self.store.run_live_discovery(self.request,fake_coordinator())
        for candidate in self.store.discovery_candidates():
            self.store.dismiss_discovery_candidate(candidate.id)
        self.store.run_live_discovery(self.request,fake_coordinator())
        self.assertFalse(self.store.discovery_candidates())
        coordinator = fake_coordinator()
        coordinator.reader.suffix = "\nA new source revision."
        refresh = DiscoveryRequest(categories=(Kind.LEARNING,), refresh_known=True)
        self.store.run_live_discovery(refresh,coordinator)
        self.assertEqual(len(self.store.discovery_candidates()),2)

    def test_run_storage_failure_rolls_back_trace_and_candidates(self):
        from unittest.mock import patch
        with patch(
            "opportunity_hunter.infrastructure.persistence.discovery_repository.SQLiteDiscoveryRepository.save",
            side_effect=RuntimeError("simulated storage failure"),
        ):
            with self.assertRaises(RuntimeError):
                self.store.run_live_discovery(self.request,fake_coordinator())
        self.assertFalse(self.store.discovery_candidates())
        self.assertFalse(self.store.load(as_of=NOW).agent_runs)
