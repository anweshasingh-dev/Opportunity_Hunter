"""Regression checks for source review, retained evidence and reminder approval boundaries."""

import unittest
from datetime import timedelta
from unittest.mock import Mock, patch

from opportunity_hunter.application.email_imports import EmailImportError
from opportunity_hunter.application.profiles import ProfileService
from opportunity_hunter.application.reminders import ReminderError
from opportunity_hunter.domain.models.application import ChecklistItemState
from opportunity_hunter.domain.models.document import DocumentBundleConfirmation
from opportunity_hunter.domain.models.profile import ProfileField
from opportunity_hunter.domain.models.reminder import ReminderStatus
from opportunity_hunter.infrastructure.documents import extract_document
from opportunity_hunter.infrastructure.n8n import N8NSettings, N8NDeliveryError
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.application_repository import SQLiteApplicationWorkspaceRepository
from opportunity_hunter.infrastructure.persistence.opportunity_repository import SQLiteOpportunityRepository
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from opportunity_hunter.infrastructure.persistence.reminder_repository import SQLiteReminderRepository
from opportunity_hunter.infrastructure.reminder_dispatch import dispatch_due_reminders
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from tests.support import FIXTURE_PATH, opportunity_with
from tests.support_verification import verified_email_source
from tests.unit.test_reminders import ReminderServiceTests


class ReviewGuardTests(ReminderServiceTests):
    service = ReminderServiceTests.service
    propose = ReminderServiceTests.propose

    def setUp(self):
        super().setUp()
        self.store = WebStore(WebSettings(self.database.path, FIXTURE_PATH))

    def changed_source(self):
        return opportunity_with(
            self.opportunity,
            source={
                **self.opportunity.source.model_dump(mode="json"),
                "id": "updated-official-source",
                "retrieved_at": (self.now + timedelta(hours=1)).isoformat(),
            },
            deadlines=tuple(
                deadline.model_copy(update={"at": deadline.at + timedelta(days=2)})
                for deadline in self.opportunity.deadlines
            ),
        )

    def test_document_value_must_agree_with_its_quote_and_quote_survives_reload(self):
        document = extract_document(
            file_name="evidence.txt", data=b"18 months of work experience",
            media_type="text/plain",
        )
        choice = DocumentBundleConfirmation(
            file_name=document.file_name, content_hash=document.content_hash,
            field=ProfileField.EXPERIENCE_MONTHS, value=60,
            quote=document.full_text, page_number=1,
        )
        with self.database.transaction() as connection:
            service = ProfileService(SQLiteProfileRepository(connection), SQLiteActivityRepository(connection))
            with self.assertRaisesRegex(ValueError, "explicitly support"):
                service.apply_document_bundle(
                    self.profile.id, expected_version=1, documents=(document,),
                    confirmations=(choice,), confirmed=True, as_of=self.now, now=self.now,
                )
            service.apply_document_bundle(
                self.profile.id, expected_version=1, documents=(document,),
                confirmations=(choice.model_copy(update={"value": 18}),),
                confirmed=True, as_of=self.now, now=self.now,
            )
        with self.database.transaction() as connection:
            loaded = SQLiteProfileRepository(connection).get(self.profile.id)
            assert loaded is not None
            fact = loaded.fact_for(ProfileField.EXPERIENCE_MONTHS)
            assert fact is not None
            self.assertEqual((fact.value, fact.evidence_quote, fact.evidence_page, fact.evidence_file),
                             (18, document.full_text, 1, "evidence.txt"))

    def test_email_cannot_import_without_official_fetch_or_with_conflicting_page(self):
        from opportunity_hunter.domain.models.email_import import EmailImportDecision
        from opportunity_hunter.domain.models.opportunity import OpportunityType
        source = self.store.email_source_from_paste(
            subject="Example scholarship", sender="Example Foundation",
            received_at=self.now,
            body="Example scholarship\nExample Foundation\nSupport for students.\n"
                 "Applicants must be currently enrolled students.\n"
                 "https://developers.google.com/machine-learning/crash-course",
        )
        decision = EmailImportDecision(
            confirmed=True, title="Example scholarship", provider="Example Foundation",
            description="Support for students.", category=OpportunityType.SCHOLARSHIP,
            source_url=source.links[0],
            requirement_quotes=("Applicants must be currently enrolled students.",),
        )
        with self.assertRaisesRegex(EmailImportError, "official source"):
            self.store.import_email(source, decision, as_of=self.now, now=self.now)
        snapshot = verified_email_source(source)
        with self.assertRaisesRegex(EmailImportError, "conflicts"):
            self.store.import_email(
                source, decision, as_of=self.now, now=self.now,
                verified_source=snapshot.model_copy(update={"text": "This page does not confirm the email."}),
            )
        self.assertEqual(len(self.store.load(as_of=self.now).matches), 24)
        result = self.store.import_email(
            source, decision, as_of=self.now, now=self.now, verified_source=snapshot,
        )
        with self.database.transaction() as connection:
            listing = SQLiteOpportunityRepository(connection).get(result.opportunity_id)
            assert listing is not None
            self.assertEqual(listing.verified_official_source, snapshot)

    def test_source_change_rebuilds_checklist_preserves_unchanged_progress_and_disarms(self):
        item = next(item for item in self.workspace.checklist if item.state == ChecklistItemState.READY
                    and item.due_at is None)
        self.store.update_application_checklist(
            self.workspace.id, {item.id: ChecklistItemState.COMPLETED}, as_of=self.now,
        )
        proposal = self.propose()
        with self.database.transaction() as connection:
            self.service(connection).review(
                self.profile.id, proposal.id, approved=True, automatic_delivery=True, now=self.now,
            )
            changed = self.changed_source()
            SQLiteOpportunityRepository(connection).save(changed)
        self.store.load(as_of=self.now + timedelta(hours=2))
        with self.database.transaction() as connection:
            workspace = SQLiteApplicationWorkspaceRepository(connection).get(self.workspace.id)
            reminder = SQLiteReminderRepository(connection).get(proposal.id)
            assert workspace is not None and reminder is not None
            assert changed.primary_deadline is not None
            self.assertEqual(workspace.snapshot_id, changed.source.id)
            self.assertEqual(next(row for row in workspace.checklist if row.id == item.id).state,
                             ChecklistItemState.COMPLETED)
            self.assertTrue(any(row.due_at == changed.primary_deadline.at for row in workspace.checklist))
            self.assertEqual(reminder.status, ReminderStatus.EXPIRED)
            self.assertFalse(reminder.automatic_delivery)
            self.assertIsNotNone(reminder.invalidation_reason)

    def test_worker_never_sends_a_stale_approved_payload(self):
        proposal = self.propose()
        with self.database.transaction() as connection:
            self.service(connection).review(
                self.profile.id, proposal.id, approved=True, automatic_delivery=True, now=self.now,
            )
            SQLiteOpportunityRepository(connection).save(self.changed_source())
        sender = Mock()
        assert proposal.remind_at is not None
        report = dispatch_due_reminders(
            self.database, N8NSettings(webhook_url="https://n8n.example.org/webhook", secret="test-secret"),
            now=proposal.remind_at, sender=sender,
        )
        self.assertEqual(report.claimed, 0)
        sender.send.assert_not_called()

    def test_manual_delivery_allows_only_one_retry_and_never_calls_provider_a_third_time(self):
        proposal = self.propose()
        self.store.approve_reminder(proposal.id, now=self.now)
        with patch(
            "opportunity_hunter.infrastructure.web_store.N8NSettings.from_environment",
            return_value=N8NSettings(webhook_url="https://n8n.example.org/webhook", secret="test-secret"),
        ), patch(
            "opportunity_hunter.infrastructure.web_store.N8NWebhookSender.send",
            side_effect=N8NDeliveryError("Provider unavailable"),
        ) as sender:
            self.store.retry_reminder_delivery(proposal.id, now=self.now)
            self.store.retry_reminder_delivery(proposal.id, now=self.now)
            with self.assertRaisesRegex(ReminderError, "one retry"):
                self.store.retry_reminder_delivery(proposal.id, now=self.now)
        self.assertEqual(sender.call_count, 2)

    def test_manual_claim_blocks_another_manual_or_scheduled_sender(self):
        proposal = self.propose()
        self.store.approve_reminder(proposal.id, now=self.now, automatic_delivery=True)
        with self.database.transaction() as connection:
            claimed = SQLiteReminderRepository(connection).claim_delivery(proposal.id, now=self.now)
            assert claimed is not None
            self.assertTrue(claimed.delivery_claimed)
        with self.database.transaction() as connection:
            repository = SQLiteReminderRepository(connection)
            self.assertIsNone(repository.claim_delivery(proposal.id, now=self.now))
            assert proposal.remind_at is not None
            self.assertEqual(repository.claim_due(now=proposal.remind_at), ())


    def test_interrupted_claim_recovery_requires_review_and_consumes_the_uncertain_attempt(self):
        proposal = self.propose()
        self.store.approve_reminder(proposal.id, now=self.now)
        with self.database.transaction() as connection:
            SQLiteReminderRepository(connection).claim_delivery(proposal.id, now=self.now)
        with self.assertRaisesRegex(ReminderError, "Confirm"):
            self.store.recover_reminder_claim(
                proposal.id, now=self.now, reviewed_not_accepted=False,
            )
        recovered = self.store.recover_reminder_claim(
            proposal.id, now=self.now, reviewed_not_accepted=True,
        )
        self.assertFalse(recovered.delivery_claimed)
        self.assertEqual(recovered.delivery_attempts, 1)
        with self.database.transaction() as connection:
            self.assertIsNotNone(SQLiteReminderRepository(connection).claim_delivery(proposal.id, now=self.now))


    def test_legacy_email_can_be_verified_and_unchanged_refetch_is_idempotent(self):
        from opportunity_hunter.application.email_imports import reviewed_email_opportunity
        from opportunity_hunter.domain.models.email_import import EmailImportDecision
        from opportunity_hunter.domain.models.opportunity import OpportunityType
        source = self.store.email_source_from_paste(
            subject="Example scholarship", sender="Example Foundation", received_at=self.now,
            body="Example scholarship\nExample Foundation\nSupport for students.\n"
                 "https://developers.google.com/machine-learning/crash-course",
        )
        decision = EmailImportDecision(
            confirmed=True, title="Example scholarship", provider="Example Foundation",
            description="Support for students.", category=OpportunityType.SCHOLARSHIP,
            source_url=source.links[0],
        )
        checked = verified_email_source(source)
        legacy = reviewed_email_opportunity(
            source, decision, now=self.now, verified_source=checked,
        ).model_copy(update={"verified_official_source": None})
        with self.database.transaction() as connection:
            SQLiteOpportunityRepository(connection).save(legacy)
        upgraded = self.store.import_email(
            source, decision, as_of=self.now, now=self.now, verified_source=checked,
        )
        self.assertTrue(upgraded.changed)
        repeated = self.store.import_email(
            source, decision, as_of=self.now, now=self.now + timedelta(hours=1),
            verified_source=checked.model_copy(update={
                "id": "new-retrieval-id", "retrieved_at": self.now + timedelta(hours=1),
            }),
        )
        self.assertFalse(repeated.changed)
        with self.database.transaction() as connection:
            listing = SQLiteOpportunityRepository(connection).get(upgraded.opportunity_id)
            assert listing is not None
            self.assertEqual(listing.verified_official_source, checked)
