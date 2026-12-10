"""End-to-end facade workflows for reviewed email imports and reminders."""

from tests.support_verification import verified_email_source

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from opportunity_hunter.domain.models.email_import import EmailImportDecision
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.domain.models.reminder import ReminderStatus
from opportunity_hunter.infrastructure.n8n import N8NDeliveryError, N8NSettings
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from tests.support import FIXTURE_PATH, expectations

BODY = """The Example Foundation scholarship supports public-interest technology students.

Applicants must be currently enrolled students.
Application deadline: 2026-12-15T23:59:00+05:30
Apply at https://developers.google.com/machine-learning/crash-course
"""


class ReviewedWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.settings = WebSettings(Path(self.directory.name) / "workflows.db", FIXTURE_PATH)
        self.store = WebStore(self.settings)
        self.store.initialize()
        self.as_of = datetime.fromisoformat(expectations()["as_of"])
        self.now = datetime.fromisoformat("2026-11-28T20:30:00+05:30")

    def email_source(self):
        return self.store.email_source_from_paste(
            subject="Example Foundation scholarship",
            sender="Example Foundation <grants@example.org>",
            received_at=self.now,
            body=BODY,
        )

    def email_decision(self, source) -> EmailImportDecision:
        draft = self.store.propose_email_opportunity(source)
        return EmailImportDecision(
            confirmed=True, title=draft.title, provider=draft.provider,
            category=OpportunityType.SCHOLARSHIP, description=draft.description,
            source_url=draft.source_url or "https://developers.google.com/machine-learning/crash-course",
            deadline_quote=draft.deadline_quote,
            requirement_quotes=draft.requirement_quotes,
        )

    def test_email_import_is_reviewed_idempotent_and_visible(self) -> None:
        source = self.email_source()
        decision = self.email_decision(source)
        first = self.store.import_email(
            source, decision, as_of=self.as_of, now=self.now,
        verified_source=verified_email_source(source),
                )
        second = self.store.import_email(
            source, decision, as_of=self.as_of,
            now=self.now.replace(minute=31),
        verified_source=verified_email_source(source),
                 )
        self.assertTrue(first.created)
        self.assertFalse(second.created)
        workspace = self.store.load(as_of=self.as_of)
        self.assertEqual(len(workspace.matches), 25)
        match = next(item for item in workspace.matches if item.opportunity.id == first.opportunity_id)
        self.assertEqual(match.opportunity.source.kind.value, "email")
        self.assertEqual(match.opportunity.category, OpportunityType.SCHOLARSHIP)
        self.assertTrue(match.opportunity.primary_deadline)
        self.assertEqual(workspace.activity[0].kind.value, "email_imported")
        self.assertEqual(
            self.store.calendar_file(first.opportunity_id).content.startswith("BEGIN:VCALENDAR"),
            True,
        )

    def test_reminder_proposal_approval_and_signed_delivery_are_separate(self) -> None:
        self.store.set_saved("internship-eligible", saved=True)
        application = self.store.start_application(
            "internship-eligible", as_of=self.as_of,
        ).workspace
        proposal = self.store.propose_reminder(
            application.id, "primary", now=self.now,
        )
        self.assertEqual(proposal.status, ReminderStatus.PROPOSED)
        approved = self.store.approve_reminder(
            proposal.id, now=self.now,
        )
        self.assertEqual(approved.status, ReminderStatus.APPROVED)
        self.assertIsNone(approved.delivered_at)

        with patch(
            "opportunity_hunter.infrastructure.web_store.N8NSettings.from_environment",
            return_value=N8NSettings(
                webhook_url="https://n8n.example.org/webhook/reminders",
                secret="local-secret",
            ),
        ), patch(
            "opportunity_hunter.infrastructure.web_store.N8NWebhookSender.send",
        ) as send:
            delivered = self.store.retry_reminder_delivery(proposal.id, now=self.now)
        self.assertIsNone(delivered.delivery_error)
        self.assertIsNotNone(delivered.proposal.delivered_at)
        send.assert_called_once()
        self.assertEqual(
            send.call_args.kwargs["idempotency_key"], proposal.idempotency_key,
        )

    def test_approved_reminder_can_be_armed_without_sending_early(self) -> None:
        self.store.set_saved("internship-eligible", saved=True)
        application = self.store.start_application(
            "internship-eligible", as_of=self.as_of,
        ).workspace
        proposal = self.store.propose_reminder(
            application.id, "primary", now=self.now,
        )
        with patch(
            "opportunity_hunter.infrastructure.web_store.N8NWebhookSender.send",
        ) as send:
            scheduled = self.store.approve_reminder(
                proposal.id,
                now=self.now,
                automatic_delivery=True,
            )
        self.assertTrue(scheduled.automatic_delivery)
        self.assertIsNotNone(scheduled.remind_at)
        self.assertIsNone(scheduled.delivered_at)
        send.assert_not_called()

    def test_delivery_failure_keeps_approval_and_requires_manual_retry(self) -> None:
        self.store.set_saved("internship-eligible", saved=True)
        application = self.store.start_application(
            "internship-eligible", as_of=self.as_of,
        ).workspace
        proposal = self.store.propose_reminder(application.id, "primary", now=self.now)
        with patch(
            "opportunity_hunter.infrastructure.web_store.N8NSettings.from_environment",
            return_value=N8NSettings(
                webhook_url="https://n8n.example.org/webhook/reminders",
                secret="local-secret",
            ),
        ), patch(
            "opportunity_hunter.infrastructure.web_store.N8NWebhookSender.send",
            side_effect=N8NDeliveryError("The webhook rejected the reminder with HTTP 503."),
        ):
            self.store.approve_reminder(proposal.id, now=self.now)
            failed = self.store.retry_reminder_delivery(proposal.id, now=self.now)
        self.assertEqual(failed.proposal.status, ReminderStatus.APPROVED)
        self.assertEqual(failed.proposal.delivery_attempts, 1)
        self.assertIsNone(failed.proposal.delivered_at)
        self.assertIn("HTTP 503", failed.delivery_error or "")
        loaded = self.store.reminder_proposals(application.id, now=self.now)
        self.assertEqual(loaded[0].delivery_attempts, 1)
        self.assertIn(
            "reminder_delivery_failed",
            [event.kind.value for event in self.store.load(as_of=self.as_of).activity],
        )
