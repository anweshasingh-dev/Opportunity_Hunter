"""Round trips, transaction failure, idempotency and historical audit evidence."""

import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from opportunity_hunter.application.matching import MatchingService
from opportunity_hunter.domain.models.opportunity import Opportunity, OpportunityType
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.errors import (
    DuplicateOpportunityError, SnapshotConflictError, VersionConflictError,
)
from opportunity_hunter.infrastructure.persistence.evaluation_repository import SQLiteEvaluationRepository
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository
from tests.support import FIXTURE_PATH, expectations, fixtures, opportunity_with, profile_with


class PersistenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "nested" / "demo.db"
        self.database = Database(self.path)
        self.database.initialize()
        self.fixture = fixtures()
        self.as_of = datetime.fromisoformat(expectations()["as_of"])

    def seed(self, connection) -> None:
        self.fixture.seed(
            SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection)
        )

    def test_seed_and_data_survive_connection_and_database_recreation(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
        reopened = Database(self.path)
        reopened.initialize()
        with reopened.transaction() as connection:
            profiles = SQLiteProfileRepository(connection)
            opportunities = SQLiteOpportunityRepository(connection)
            self.assertEqual(profiles.get(self.fixture.profile.id), self.fixture.profile)
            self.assertEqual(opportunities.list(), tuple(sorted(self.fixture.opportunities, key=lambda item: item.id)))

    def test_fixture_seed_is_idempotent(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
            self.seed(connection)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM profiles").fetchone()[0], 1)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0], 24)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM source_snapshots").fetchone()[0], 24)

    def test_all_categories_can_be_filtered(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
            repository = SQLiteOpportunityRepository(connection)
            for category in OpportunityType:
                with self.subTest(category=category):
                    records = repository.list(category)
                    self.assertTrue(records)
                    self.assertTrue(all(item.category == category for item in records))

    def test_profile_edits_need_new_version_and_keep_original(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
            repository = SQLiteProfileRepository(connection)
            with self.assertRaises(VersionConflictError):
                repository.save(profile_with(self.fixture.profile, display_name="Changed"))
            updated = profile_with(self.fixture.profile, version=2, display_name="Changed")
            repository.save(updated)
            self.fixture.seed(repository, SQLiteOpportunityRepository(connection))
            self.assertEqual(repository.get(updated.id), updated)
            self.assertEqual(repository.get(updated.id, 1), self.fixture.profile)

    def test_canonical_url_prevents_duplicate_listings(self) -> None:
        original = self.fixture.opportunities[0]
        with self.database.transaction() as connection:
            repository = SQLiteOpportunityRepository(connection)
            repository.save(original)
            source = original.source.model_dump(mode="json")
            duplicate = opportunity_with(
                original, id="duplicate",
                source={**source, "id": "duplicate-snapshot", "url": source["url"] + "#details"},
            )
            with self.assertRaises(DuplicateOpportunityError):
                repository.save(duplicate)

    def test_changed_deadline_keeps_snapshot_and_original_evaluation(self) -> None:
        changed = Opportunity.model_validate_json(
            (FIXTURE_PATH / "changes" / "internship_deadline_changed.json").read_text(encoding="utf-8")
        )
        with self.database.transaction() as connection:
            self.seed(connection)
            profiles = SQLiteProfileRepository(connection)
            opportunities = SQLiteOpportunityRepository(connection)
            evaluations = SQLiteEvaluationRepository(connection)
            service = MatchingService(profiles, opportunities, evaluations)
            old = service.evaluate(self.fixture.profile.id, changed.id, as_of=self.as_of)
            opportunities.save(changed)
            new = service.evaluate(
                self.fixture.profile.id, changed.id, as_of=self.as_of + timedelta(days=1)
            )
            self.assertEqual(old.availability.value, "open")
            self.assertEqual(new.availability.value, "closed")
            self.assertEqual(evaluations.get(old.id), old)
            self.assertNotEqual(old.snapshot_id, new.snapshot_id)
            snapshot = opportunities.get_snapshot(old.snapshot_id)
            assert snapshot is not None
            self.assertEqual(snapshot.source.id, old.snapshot_id)
            self.fixture.seed(profiles, opportunities)
            self.assertEqual(opportunities.get(changed.id), changed)

    def test_snapshot_cannot_be_rewritten(self) -> None:
        original = self.fixture.opportunities[0]
        with self.database.transaction() as connection:
            repository = SQLiteOpportunityRepository(connection)
            repository.save(original)
            with self.assertRaises(SnapshotConflictError):
                repository.save(opportunity_with(original, title="Changed without a new snapshot"))

    def test_evaluation_round_trip_preserves_fact_and_source_evidence(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
            evaluations = SQLiteEvaluationRepository(connection)
            result = MatchingService(
                SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection), evaluations
            ).evaluate(self.fixture.profile.id, "internship-eligible", as_of=self.as_of)
            result_id = result.id
        with self.database.transaction() as connection:
            loaded = SQLiteEvaluationRepository(connection).get(result_id)
            self.assertEqual(loaded, result)
            assert loaded is not None
            self.assertTrue(all(item.profile_evidence_ref for item in loaded.results))
            self.assertTrue(all(item.source_url for item in loaded.results))

    def test_saving_a_match_twice_does_not_duplicate_it(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
            repository = SQLiteSavedMatchRepository(connection)
            for _ in range(2):
                repository.save(self.fixture.profile.id, "internship-eligible", saved_at=self.as_of)
        with self.database.transaction() as connection:
            repository = SQLiteSavedMatchRepository(connection)
            self.assertEqual(repository.list_ids(self.fixture.profile.id), ("internship-eligible",))

    def test_foreign_keys_reject_nonexistent_profile(self) -> None:
        with self.database.transaction() as connection:
            self.seed(connection)
            with self.assertRaises(sqlite3.IntegrityError):
                SQLiteSavedMatchRepository(connection).save(
                    "missing-profile", "internship-eligible", saved_at=self.as_of
                )

    def test_failed_transaction_rolls_back_the_entire_seed(self) -> None:
        with self.assertRaises(RuntimeError):
            with self.database.transaction() as connection:
                self.seed(connection)
                raise RuntimeError("simulated import failure")
        with self.database.transaction() as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM profiles").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM opportunities").fetchone()[0], 0)
