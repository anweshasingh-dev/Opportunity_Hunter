"""Application workspace creation, persistence and checklist state changes."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from opportunity_hunter.application.applications import ApplicationService, build_checklist
from opportunity_hunter.domain.models.activity import ActivityKind
from opportunity_hunter.domain.models.application import ChecklistItemState
from opportunity_hunter.domain.models.profile import (
    EvidenceType,
    ProfileFact,
    ProfileField,
    VerificationState,
)
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.application_repository import (
    SQLiteApplicationWorkspaceRepository,
)
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository
from tests.support import expectations, fixtures, profile_with


class ApplicationWorkspaceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / "application.db")
        self.database.initialize()
        self.fixture = fixtures()
        self.as_of = datetime.fromisoformat(expectations()["as_of"])
        with self.database.transaction() as connection:
            self.fixture.seed(
                SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection)
            )

    @staticmethod
    def service(connection) -> ApplicationService:
        return ApplicationService(
            SQLiteProfileRepository(connection),
            SQLiteOpportunityRepository(connection),
            SQLiteSavedMatchRepository(connection),
            SQLiteApplicationWorkspaceRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def test_start_requires_a_saved_opportunity(self) -> None:
        with self.database.transaction() as connection:
            with self.assertRaisesRegex(ValueError, "Save this opportunity"):
                self.service(connection).start(
                    self.fixture.profile.id, "internship-eligible",
                    as_of=self.as_of, now=self.as_of,
                )

    def test_start_is_idempotent_and_round_trips_with_stable_items(self) -> None:
        with self.database.transaction() as connection:
            saved = SQLiteSavedMatchRepository(connection)
            saved.save(self.fixture.profile.id, "internship-eligible", saved_at=self.as_of)
            first = self.service(connection).start(
                self.fixture.profile.id, "internship-eligible",
                as_of=self.as_of, now=self.as_of,
            )
            second = self.service(connection).start(
                self.fixture.profile.id, "internship-eligible",
                as_of=self.as_of, now=self.as_of + timedelta(minutes=1),
            )
            self.assertTrue(first.created)
            self.assertFalse(second.created)
            self.assertEqual(second.workspace, first.workspace)
            self.assertTrue(first.workspace.checklist)
            self.assertEqual(
                len({item.id for item in first.workspace.checklist}),
                len(first.workspace.checklist),
            )
            events = SQLiteActivityRepository(connection).list(self.fixture.profile.id)
            self.assertEqual([event.kind for event in events], [ActivityKind.APPLICATION_STARTED])
        with self.database.transaction() as connection:
            loaded = SQLiteApplicationWorkspaceRepository(connection).get(first.workspace.id)
            self.assertEqual(loaded, first.workspace)

    def test_missing_profile_fact_is_exposed_and_locked(self) -> None:
        with self.database.transaction() as connection:
            saved = SQLiteSavedMatchRepository(connection)
            saved.save(self.fixture.profile.id, "scholarship-income", saved_at=self.as_of)
            result = self.service(connection).start(
                self.fixture.profile.id, "scholarship-income",
                as_of=self.as_of, now=self.as_of,
            )
            workspace = result.workspace
            self.assertIn(ProfileField.ANNUAL_INCOME, workspace.missing_profile_fields)
            locked = next(item for item in workspace.checklist if item.missing_profile_field)
            self.assertEqual(locked.state, ChecklistItemState.MISSING)
            with self.assertRaisesRegex(ValueError, "missing profile fact"):
                self.service(connection).update_states(
                    self.fixture.profile.id, workspace.id,
                    {locked.id: ChecklistItemState.READY},
                    as_of=self.as_of,
                    now=self.as_of + timedelta(minutes=1),
                )

    def test_ready_item_can_be_completed_and_persists(self) -> None:
        with self.database.transaction() as connection:
            saved = SQLiteSavedMatchRepository(connection)
            saved.save(self.fixture.profile.id, "internship-eligible", saved_at=self.as_of)
            workspace = self.service(connection).start(
                self.fixture.profile.id, "internship-eligible",
                as_of=self.as_of, now=self.as_of,
            ).workspace
            item = next(item for item in workspace.checklist if item.state == ChecklistItemState.READY)
            updated = self.service(connection).update_states(
                self.fixture.profile.id, workspace.id,
                {item.id: ChecklistItemState.COMPLETED},
                as_of=self.as_of,
                now=self.as_of + timedelta(minutes=1),
            )
            self.assertEqual(updated.count(ChecklistItemState.COMPLETED), 1)
        with self.database.transaction() as connection:
            loaded = SQLiteApplicationWorkspaceRepository(connection).get(workspace.id)
            assert loaded is not None
            self.assertEqual(loaded.count(ChecklistItemState.COMPLETED), 1)

    def test_verified_profile_update_unlocks_a_missing_fact_item(self) -> None:
        with self.database.transaction() as connection:
            saved = SQLiteSavedMatchRepository(connection)
            saved.save(self.fixture.profile.id, "scholarship-income", saved_at=self.as_of)
            service = self.service(connection)
            workspace = service.start(
                self.fixture.profile.id, "scholarship-income",
                as_of=self.as_of, now=self.as_of,
            ).workspace
            locked = next(item for item in workspace.checklist if item.missing_profile_field)
            income = ProfileFact(
                id="confirmed-income",
                field=ProfileField.ANNUAL_INCOME,
                value=250000,
                evidence_type=EvidenceType.SYNTHETIC,
                evidence_ref="profile-editor:test",
                verification=VerificationState.VERIFIED,
                verified_at=self.as_of,
            )
            SQLiteProfileRepository(connection).save(profile_with(
                self.fixture.profile,
                version=2,
                facts=(*self.fixture.profile.facts, income.model_dump(mode="json")),
            ))
            updated = service.update_states(
                self.fixture.profile.id,
                workspace.id,
                {locked.id: ChecklistItemState.READY},
                as_of=self.as_of,
                now=self.as_of + timedelta(minutes=1),
            )
            unlocked = next(item for item in updated.checklist if item.id == locked.id)
            self.assertEqual(unlocked.state, ChecklistItemState.READY)
            self.assertIsNone(unlocked.missing_profile_field)
            self.assertEqual(updated.profile_version, 2)

    def test_checklist_generation_is_deterministic(self) -> None:
        opportunity = next(
            item for item in self.fixture.opportunities if item.id == "internship-eligible"
        )
        first = build_checklist("workspace-id", self.fixture.profile, opportunity, as_of=self.as_of)
        second = build_checklist("workspace-id", self.fixture.profile, opportunity, as_of=self.as_of)
        self.assertEqual(first, second)

