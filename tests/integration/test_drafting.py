"""Verified drafting, claim blocking, revisions and approval persistence."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from opportunity_hunter.application.applications import ApplicationService
from opportunity_hunter.application.drafting import (
    DraftingError,
    DraftingService,
    deterministic_proposal,
)
from opportunity_hunter.domain.models.activity import ActivityKind
from opportunity_hunter.domain.models.draft import DraftProposal, DraftSelection, DraftStatus
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.application_repository import (
    SQLiteApplicationWorkspaceRepository,
)
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.draft_repository import (
    SQLiteApplicationDraftRepository,
)
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.saved_match_repository import SQLiteSavedMatchRepository
from tests.support import expectations, fixtures


class VerifiedDraftingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / "drafting.db")
        self.database.initialize()
        self.fixture = fixtures()
        self.as_of = datetime.fromisoformat(expectations()["as_of"])
        with self.database.transaction() as connection:
            self.fixture.seed(
                SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection)
            )
            SQLiteSavedMatchRepository(connection).save(
                self.fixture.profile.id, "internship-eligible", saved_at=self.as_of,
            )
            self.workspace = ApplicationService(
                SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection),
                SQLiteSavedMatchRepository(connection),
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteActivityRepository(connection),
            ).start(
                self.fixture.profile.id, "internship-eligible",
                as_of=self.as_of, now=self.as_of,
            ).workspace

    @staticmethod
    def service(connection) -> DraftingService:
        return DraftingService(
            SQLiteProfileRepository(connection),
            SQLiteOpportunityRepository(connection),
            SQLiteApplicationWorkspaceRepository(connection),
            SQLiteApplicationDraftRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def test_deterministic_draft_uses_only_allowlisted_facts_and_persists(self) -> None:
        with self.database.transaction() as connection:
            service = self.service(connection)
            request = service.prepare(
                self.fixture.profile.id, self.workspace.id, as_of=self.as_of,
            )
            draft = service.create(
                request, deterministic_proposal(request), as_of=self.as_of,
                now=self.as_of + timedelta(minutes=1),
            )
            allowlist = {fact.id for fact in request.facts}
            self.assertTrue(draft.is_fully_supported)
            self.assertTrue(all(set(section.fact_ids) <= allowlist for section in draft.sections))
            self.assertTrue(all("my profile says" in section.text for section in draft.sections))
        with self.database.transaction() as connection:
            loaded = SQLiteApplicationDraftRepository(connection).latest(self.workspace.id)
            self.assertEqual(loaded, draft)

    def test_unknown_fact_is_blocked_and_cannot_be_approved(self) -> None:
        with self.database.transaction() as connection:
            service = self.service(connection)
            request = service.prepare(
                self.fixture.profile.id, self.workspace.id, as_of=self.as_of,
            )
            proposal = DraftProposal(
                provider="test", model="malicious-output", prompt_version="test-v1",
                selections=tuple(
                    DraftSelection(
                        requirement_id=requirement.id,
                        fact_ids=("invented-award",),
                    )
                    for requirement in request.requirements
                ),
            )
            draft = service.create(
                request, proposal, as_of=self.as_of,
                now=self.as_of + timedelta(minutes=1),
            )
            self.assertFalse(draft.is_fully_supported)
            self.assertTrue(all(section.text.startswith("[Add") for section in draft.sections))
            self.assertTrue(all("invented-award" not in section.text for section in draft.sections))
            with self.assertRaisesRegex(DraftingError, "unsupported"):
                service.approve(
                    self.fixture.profile.id, draft.id,
                    as_of=self.as_of, now=self.as_of + timedelta(minutes=2),
                )

    def test_reviewed_revision_can_be_approved_and_history_is_retained(self) -> None:
        with self.database.transaction() as connection:
            service = self.service(connection)
            request = service.prepare(
                self.fixture.profile.id, self.workspace.id, as_of=self.as_of,
            )
            blocked = service.create(
                request,
                DraftProposal(
                    provider="test", model="empty", prompt_version="test-v1",
                    selections=(),
                ),
                as_of=self.as_of, now=self.as_of + timedelta(minutes=1),
            )
            selections = {
                requirement.id: tuple(
                    fact.id for fact in request.facts if fact.field == requirement.profile_field
                )
                for requirement in request.requirements
            }
            revised = service.revise(
                self.fixture.profile.id, self.workspace.id, selections,
                as_of=self.as_of, now=self.as_of + timedelta(minutes=2),
            )
            approved = service.approve(
                self.fixture.profile.id, revised.id,
                as_of=self.as_of, now=self.as_of + timedelta(minutes=3),
            )
            self.assertEqual(blocked.revision, 1)
            self.assertEqual(revised.revision, 2)
            self.assertEqual(approved.status, DraftStatus.APPROVED)
            self.assertEqual(len(SQLiteApplicationDraftRepository(connection).list(self.workspace.id)), 2)
            kinds = [
                event.kind for event in SQLiteActivityRepository(connection).list(
                    self.fixture.profile.id
                )
            ]
            self.assertIn(ActivityKind.DRAFT_CREATED, kinds)
            self.assertIn(ActivityKind.DRAFT_REVISED, kinds)
            self.assertIn(ActivityKind.DRAFT_APPROVED, kinds)

    def test_edited_wording_needs_user_review_and_survives_reload(self) -> None:
        with self.database.transaction() as connection:
            service = self.service(connection)
            request = service.prepare(self.fixture.profile.id, self.workspace.id, as_of=self.as_of)
            selections = {
                item.id: tuple(fact.id for fact in request.facts if fact.field == item.profile_field)
                for item in request.requirements
            }
            edited = service.revise(
                self.fixture.profile.id, self.workspace.id, selections,
                edits={request.requirements[0].id: "I use Python and SQL in my studies."},
                as_of=self.as_of, now=self.as_of + timedelta(minutes=1),
            )
            self.assertTrue(edited.sections[0].user_edited)
            with self.assertRaisesRegex(DraftingError, "Review your edited wording"):
                service.approve(
                    self.fixture.profile.id, edited.id, as_of=self.as_of,
                    now=self.as_of + timedelta(minutes=2),
                )
        with self.database.transaction() as connection:
            service = self.service(connection)
            loaded = SQLiteApplicationDraftRepository(connection).latest(self.workspace.id)
            self.assertEqual(loaded, edited)
            approved = service.approve(
                self.fixture.profile.id, edited.id, as_of=self.as_of,
                now=self.as_of + timedelta(minutes=3), reviewed_edits=True,
            )
            self.assertEqual(approved.status, DraftStatus.APPROVED)
