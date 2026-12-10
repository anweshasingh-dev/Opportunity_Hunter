"""Reminder proposal, approval, expiry and delivery-state invariants."""

import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock

from pydantic import ValidationError

from opportunity_hunter.application.applications import ApplicationService
from opportunity_hunter.application.reminders import (
    ReminderError,
    ReminderService,
    build_reminder_message,
)
from opportunity_hunter.domain.models.application import ChecklistItemState
from opportunity_hunter.domain.models.opportunity import OpportunityDeadline
from opportunity_hunter.domain.models.reminder import (
    ReminderProposal,
    ReminderStatus,
    reminder_payload_hash,
)
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.application_repository import (
    SQLiteApplicationWorkspaceRepository,
)
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.opportunity_repository import (
    SQLiteOpportunityRepository,
)
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.reminder_repository import (
    SQLiteReminderRepository,
)
from opportunity_hunter.infrastructure.persistence.saved_match_repository import (
    SQLiteSavedMatchRepository,
)
from opportunity_hunter.infrastructure.n8n import N8NSettings
from opportunity_hunter.infrastructure.reminder_dispatch import dispatch_due_reminders
from tests.support import fixtures


class ReminderServiceTests(unittest.TestCase):
    deadline: OpportunityDeadline

    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / "reminders.db")
        self.database.initialize()
        self.fixture = fixtures()
        self.now = datetime.fromisoformat("2026-11-28T20:30:00+05:30")
        self.profile = self.fixture.profile
        self.opportunity = next(
            item for item in self.fixture.opportunities if item.id == "internship-eligible"
        )
        with self.database.transaction() as connection:
            self.fixture.seed(
                SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection),
            )
            SQLiteSavedMatchRepository(connection).save(
                self.profile.id, self.opportunity.id, saved_at=self.now,
            )
            self.workspace = ApplicationService(
                SQLiteProfileRepository(connection),
                SQLiteOpportunityRepository(connection),
                SQLiteSavedMatchRepository(connection),
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteActivityRepository(connection),
            ).start(
                self.profile.id, self.opportunity.id, as_of=self.now, now=self.now,
            ).workspace
        deadline = self.opportunity.primary_deadline
        assert deadline is not None
        self.deadline = deadline

    def service(self, connection) -> ReminderService:
        return ReminderService(
            SQLiteApplicationWorkspaceRepository(connection),
            SQLiteOpportunityRepository(connection),
            SQLiteReminderRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def propose(self, *, now: datetime | None = None) -> ReminderProposal:
        with self.database.transaction() as connection:
            return self.service(connection).propose(
                self.profile.id, self.workspace.id, self.deadline.id,
                now=now or self.now,
            )

    def test_message_is_built_from_the_exact_checklist_and_deadline(self) -> None:
        subject, message = build_reminder_message(
            self.workspace, self.opportunity, self.deadline,
        )
        self.assertIn(self.opportunity.title, subject)
        self.assertIn(self.deadline.label, message)
        self.assertIn(self.deadline.at.isoformat(), message)
        missing = self.workspace.count(ChecklistItemState.MISSING)
        ready = self.workspace.count(ChecklistItemState.READY)
        completed = self.workspace.count(ChecklistItemState.COMPLETED)
        self.assertIn(
            f"{missing} missing, {ready} ready, {completed} completed", message,
        )
        self.assertIn(self.opportunity.source.url, message)

    def test_proposal_is_idempotent_and_requires_a_future_fixed_deadline(self) -> None:
        first = self.propose()
        second = self.propose(now=self.now + timedelta(minutes=5))
        self.assertEqual(first, second)
        self.assertEqual(first.status, ReminderStatus.PROPOSED)
        self.assertEqual(first.delivery_attempts, 0)
        with self.assertRaisesRegex(ReminderError, "already passed"):
            self.propose(now=self.deadline.at + timedelta(minutes=1))
        with self.database.transaction() as connection:
            events = SQLiteActivityRepository(connection).list(self.profile.id)
            self.assertEqual(events[0].kind.value, "reminder_proposed")
            self.assertEqual(
                sum(event.kind.value == "reminder_proposed" for event in events), 1,
            )

    def test_proposal_inside_lead_window_stays_idempotent_and_due(self) -> None:
        inside_window = self.deadline.at - timedelta(days=2)
        first = self.propose(now=inside_window)
        second = self.propose(now=inside_window + timedelta(minutes=5))
        self.assertEqual(first, second)
        assert first.remind_at is not None
        self.assertLess(first.remind_at, inside_window)

    def test_approval_and_denial_are_explicit_and_final(self) -> None:
        proposal = self.propose()
        with self.database.transaction() as connection:
            approved = self.service(connection).review(
                self.profile.id, proposal.id, approved=True,
                now=self.now + timedelta(hours=1),
            )
            self.assertEqual(approved.status, ReminderStatus.APPROVED)
            self.assertIsNotNone(approved.reviewed_at)
            with self.assertRaisesRegex(ReminderError, "Only a proposed"):
                self.service(connection).review(
                    self.profile.id, proposal.id, approved=False,
                    now=self.now + timedelta(hours=2),
                )

        with self.database.transaction() as connection:
            item = next(
                item for item in self.workspace.checklist
                if item.state == ChecklistItemState.READY
            )
            ApplicationService(
                SQLiteProfileRepository(connection),
                SQLiteOpportunityRepository(connection),
                SQLiteSavedMatchRepository(connection),
                SQLiteApplicationWorkspaceRepository(connection),
                SQLiteActivityRepository(connection),
            ).update_states(
                self.profile.id, self.workspace.id,
                {item.id: ChecklistItemState.COMPLETED},
                as_of=self.now, now=self.now + timedelta(hours=2, minutes=30),
            )
            second = self.service(connection).propose(
                self.profile.id, self.workspace.id, self.deadline.id,
                now=self.now + timedelta(hours=3),
            )
            self.assertNotEqual(second.id, proposal.id)
        with self.database.transaction() as connection:
            denied = self.service(connection).review(
                self.profile.id, second.id, approved=False,
                now=self.now + timedelta(hours=4),
            )
            self.assertEqual(denied.status, ReminderStatus.DENIED)
            self.assertIsNone(denied.delivered_at)

    def test_overdue_proposals_expire_before_listing(self) -> None:
        proposal = self.propose()
        with self.database.transaction() as connection:
            listed = self.service(connection).list_for_workspace(
                self.profile.id, self.workspace.id,
                now=self.deadline.at + timedelta(minutes=1),
            )
            self.assertEqual([item.status for item in listed], [ReminderStatus.EXPIRED])
            self.assertEqual(listed[0].id, proposal.id)

    def test_delivery_success_failure_and_manual_retry_are_recorded(self) -> None:
        proposal = self.propose()
        with self.database.transaction() as connection:
            self.service(connection).review(
                self.profile.id, proposal.id, approved=True, now=self.now,
            )
            failed = self.service(connection).record_delivery(
                self.profile.id, proposal.id, delivered=False,
                error="HTTP 500 internal error", now=self.now + timedelta(minutes=1),
            )
            self.assertEqual(failed.delivery_attempts, 1)
            self.assertEqual(failed.status, ReminderStatus.APPROVED)
            self.assertIsNone(failed.delivered_at)
            self.assertIn("HTTP 500", failed.delivery_error or "")
            delivered = self.service(connection).record_delivery(
                self.profile.id, proposal.id, delivered=True,
                now=self.now + timedelta(minutes=2),
            )
            self.assertEqual(delivered.delivery_attempts, 2)
            self.assertIsNotNone(delivered.delivered_at)
            self.assertIsNone(delivered.delivery_error)
            again = self.service(connection).record_delivery(
                self.profile.id, proposal.id, delivered=True,
                now=self.now + timedelta(minutes=3),
            )
            self.assertEqual(again.delivery_attempts, 2)

    def test_approved_automatic_reminder_is_claimed_and_delivered_once(self) -> None:
        proposal = self.propose()
        self.assertEqual(proposal.remind_at, self.deadline.at - timedelta(days=3))
        with self.database.transaction() as connection:
            approved = self.service(connection).review(
                self.profile.id,
                proposal.id,
                approved=True,
                automatic_delivery=True,
                now=self.now + timedelta(hours=1),
            )
            self.assertTrue(approved.automatic_delivery)
            assert approved.remind_at is not None
            self.assertEqual(
                SQLiteReminderRepository(connection).claim_due(
                    now=approved.remind_at - timedelta(seconds=1),
                ),
                (),
            )

        sender = Mock()
        settings = N8NSettings(
            webhook_url="https://n8n.example.org/webhook/reminders",
            secret="local-secret",
        )
        first = dispatch_due_reminders(
            self.database, settings, now=approved.remind_at, sender=sender,
        )
        second = dispatch_due_reminders(
            self.database,
            settings,
            now=approved.remind_at + timedelta(minutes=1),
            sender=sender,
        )
        self.assertEqual((first.claimed, first.delivered, first.failed), (1, 1, 0))
        self.assertEqual(second.claimed, 0)
        sender.send.assert_called_once()
        with self.database.transaction() as connection:
            stored = SQLiteReminderRepository(connection).get(proposal.id)
        assert stored is not None
        self.assertFalse(stored.automatic_delivery)
        self.assertEqual(stored.delivery_attempts, 1)
        self.assertIsNotNone(stored.delivered_at)

    def test_payload_hash_detects_a_changed_message(self) -> None:
        proposal = self.propose()
        with self.assertRaisesRegex(ValidationError, "payload hash"):
            ReminderProposal.model_validate({
                **proposal.model_dump(), "message": proposal.message + "\nExtra instruction.",
            })
        expected = reminder_payload_hash(
            profile_id=proposal.profile_id, workspace_id=proposal.workspace_id,
            opportunity_id=proposal.opportunity_id, deadline_id=proposal.deadline_id,
            deadline_at=proposal.deadline_at, subject=proposal.subject,
            message=proposal.message, remind_at=proposal.remind_at,
            source_snapshot_id=proposal.source_snapshot_id,
        )
        self.assertEqual(proposal.payload_hash, expected)
