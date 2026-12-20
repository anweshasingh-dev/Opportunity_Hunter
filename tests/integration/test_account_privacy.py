"""Account boundaries and consent are enforced without external services."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from pydantic import SecretStr
from opportunity_hunter.application.privacy import ModelConsent, ConsentRequiredError, require_consent
from opportunity_hunter.domain.models.discovery import DiscoveryRequest
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.accounts import AccountIdentity
from opportunity_hunter.infrastructure.config import LLMSettings
from opportunity_hunter.infrastructure.document_llm import GeminiDocumentProfiler
from opportunity_hunter.infrastructure.document_privacy import sharing_document
from opportunity_hunter.infrastructure.documents import extract_document
from opportunity_hunter.infrastructure.web_store import WebSettings, WebStore
from tests.support import FIXTURE_PATH, expectations
from tests.support_discovery import fake_coordinator

def account(subject):
    return AccountIdentity.from_claims({"is_logged_in": True, "iss": "https://identity.example.org",
        "sub": subject, "name": subject, "exp": datetime.now(timezone.utc).timestamp() + 3600})

class AccountPrivacyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.settings = WebSettings(Path(directory.name) / "legacy.db", FIXTURE_PATH)
        self.alice, self.bob = account("Alice"), account("Bob")
        self.first = WebStore(self.settings, account=self.alice)
        self.second = WebStore(self.settings, account=self.bob)
        self.first.initialize()
        self.second.initialize()
        self.now = datetime.fromisoformat(expectations()["as_of"])

    def test_new_accounts_are_empty_and_never_adopt_legacy_data(self):
        legacy = WebStore(self.settings)
        legacy.initialize()
        legacy.set_saved("internship-eligible", saved=True)
        for store in (self.first, self.second):
            data = store.load(as_of=self.now)
            self.assertFalse(data.profile.facts)
            self.assertFalse(data.profile.is_synthetic)
            self.assertFalse(any(item.saved for item in data.matches))
        self.assertNotEqual(self.first.settings.database_path, self.second.settings.database_path)

    def test_bookmarks_import_queue_and_application_ids_are_private_and_persistent(self):
        self.first.set_saved("internship-eligible", saved=True)
        workspace = self.first.start_application("internship-eligible", as_of=self.now).workspace
        self.assertIsNone(self.second.application(workspace.id))
        self.assertFalse(self.second.applications())
        self.assertFalse(self.second.load(as_of=self.now).activity)
        self.first.run_live_discovery(DiscoveryRequest(categories=(OpportunityType.LEARNING,)), fake_coordinator())
        self.assertTrue(self.first.discovery_candidates())
        self.assertFalse(self.second.discovery_candidates())
        foreign = self.first.discovery_candidates()[0]
        self.second.dismiss_discovery_candidate(foreign.id)
        self.assertTrue(self.first.discovery_candidates())
        reopened = WebStore(self.settings, account=account("Alice"))
        self.assertEqual(reopened.application(workspace.id), self.first.application(workspace.id))
        self.assertTrue(any(item.saved for item in reopened.load(as_of=self.now).matches))
        with self.assertRaises((ValueError, LookupError)):
            self.second.generate_application_draft(workspace.id, as_of=self.now)

    def test_drafts_and_reminders_cannot_be_read_or_approved_across_accounts(self):
        self.first.set_saved("internship-eligible", saved=True)
        workspace = self.first.start_application("internship-eligible", as_of=self.now).workspace
        draft = self.first.generate_application_draft(workspace.id, as_of=self.now)
        self.assertFalse(self.second.application_drafts(workspace.id))
        with self.assertRaises((ValueError, LookupError)):
            self.second.approve_application_draft(draft.id, as_of=self.now)
        deadline = next(item.opportunity.primary_deadline for item in self.first.load(as_of=self.now).matches
                        if item.opportunity.id == "internship-eligible")
        assert deadline is not None
        reminder = self.first.propose_reminder(workspace.id, deadline.id, now=self.now)
        with self.assertRaises((ValueError, LookupError)):
            self.second.approve_reminder(reminder.id, now=self.now)
        self.assertFalse(self.first.n8n_webhook_status()[0])
        with self.assertRaises(ValueError):
            self.first.approve_reminder(reminder.id, now=self.now, automatic_delivery=True)

    def test_local_documents_never_create_a_client_even_when_key_is_configured(self):
        doc = self.document()
        with patch("opportunity_hunter.infrastructure.document_llm.genai.Client") as client:
            with patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
                       return_value=LLMSettings(api_key=SecretStr("test-key"))):
                result = self.first.propose_document_bundle((doc,))
        client.assert_not_called()
        self.assertEqual(result.engine, "Local deterministic parser")

    @staticmethod
    def document():
        return extract_document(file_name="Alice-private-resume.txt", media_type="text/plain",
            data=b"Skills: Python, SQL\nEmail: alice@example.org\nPhone: +91 98765 43210\n")

    def test_missing_changed_or_other_account_consent_blocks_before_client_creation(self):
        settings = LLMSettings(api_key=SecretStr("test-key"))
        documents = (sharing_document(self.document(), 1),)
        payload, _ = GeminiDocumentProfiler(settings)._build_payload(documents)
        good = ModelConsent.grant(profile_id=self.first.profile_id, provider=settings.provider,
            model=settings.model, purpose="document_profile", payload=payload)
        bad = [None, replace(good, profile_id=self.second.profile_id),
               replace(good, payload_hash="0"*64), replace(good, purpose="application_draft"),
               replace(good, model="different-model"),
               replace(good, approved_at=datetime.now(timezone.utc)-timedelta(minutes=16))]
        with patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment", return_value=settings):
            with patch("opportunity_hunter.infrastructure.document_llm.genai.Client") as client:
                for consent in bad:
                    with self.subTest(consent=consent), self.assertRaises(ConsentRequiredError):
                        self.first.propose_document_bundle(documents, use_model=True, consent=consent)
                client.assert_not_called()

    def test_approved_sharing_records_only_receipt_and_is_not_reusable(self):
        settings = LLMSettings(api_key=SecretStr("test-key"))
        docs = (sharing_document(self.document(), 1),)
        payload, _ = GeminiDocumentProfiler(settings)._build_payload(docs)
        consent = ModelConsent.grant(profile_id=self.first.profile_id, provider=settings.provider,
            model=settings.model, purpose="document_profile", payload=payload)
        with patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment", return_value=settings):
            with patch("opportunity_hunter.infrastructure.document_llm.GeminiDocumentProfiler.extract",
                       return_value=self.first.propose_document_bundle(docs)) as extract:
                self.first.propose_document_bundle(docs, use_model=True, consent=consent)
                extract.assert_called_once()
                with self.assertRaises(ConsentRequiredError):
                    self.first.propose_document_bundle(docs, use_model=True, consent=consent)
        receipt = next(event for event in self.first.load(as_of=self.now).activity if event.id == consent.id)
        self.assertNotIn("alice@example.org", receipt.description)
        self.assertNotIn("Skills: Python", receipt.description)
        self.assertEqual(json.loads(receipt.description)["payload_hash"], consent.payload_hash)

    def test_redaction_removes_contact_details_and_filename(self):
        shared = sharing_document(self.document(), 1)
        self.assertEqual(shared.file_name, "document-1.txt")
        self.assertNotIn("alice@example.org", shared.full_text)
        self.assertNotIn("98765", shared.full_text)
        self.assertIn("Python", shared.full_text)

    def test_missing_or_expired_verified_claims_fail_closed(self):
        for claims in ({}, {"is_logged_in": True, "iss": "issuer", "sub": "subject", "exp": 1}):
            with self.assertRaises(ValueError):
                AccountIdentity.from_claims(claims)
        with self.assertRaises(ValueError):
            AccountIdentity("../../other-user")
        changed_name = AccountIdentity.from_claims({"is_logged_in": True, "iss": "https://identity.example.org",
            "sub": "Alice", "name": "Changed name", "exp": datetime.now(timezone.utc).timestamp()+3600})
        self.assertEqual(changed_name.key, self.alice.key)

    def test_profile_preferences_and_imported_source_text_are_account_private(self):
        from opportunity_hunter.domain.models.profile import ProfileField
        from opportunity_hunter.domain.models.preferences import WorkModePreference
        from opportunity_hunter.domain.models.opportunity import CommunicationLoad
        from opportunity_hunter.application.ingestion import ImportDecision
        from tests.support_imports import import_preview
        self.first.update_profile(expected_version=1, display_name="Alice updated", goals=("learning",),
            values={ProfileField.COUNTRY: "India"}, confirm_changed_facts=True, as_of=self.now)
        self.first.save_preferences(expected_version=0, raw_notes="Alice private notes",
            priority_categories=(OpportunityType.LEARNING,), work_mode=WorkModePreference.REMOTE,
            min_hours_per_week=None, max_hours_per_week=20, meeting_load=CommunicationLoad.UNSPECIFIED,
            confirmed=True, now=self.now)
        imported = self.first.import_preview(import_preview(),
            ImportDecision(confirmed=True, category=OpportunityType.LEARNING), as_of=self.now).opportunity
        bob = self.second.load(as_of=self.now)
        self.assertEqual(bob.profile.display_name, "Bob")
        self.assertFalse(bob.profile.facts)
        self.assertIsNone(bob.preferences)
        self.assertFalse(bob.activity)
        self.assertNotIn(imported.id, [item.opportunity.id for item in bob.matches])
        with self.second.database.transaction() as connection:
            self.assertIsNone(connection.execute("SELECT id FROM source_snapshots WHERE opportunity_id=?",
                                                (imported.id,)).fetchone())

    def test_drafting_also_requires_private_request_consent(self):
        self.first.set_saved("internship-eligible", saved=True)
        workspace = self.first.start_application("internship-eligible", as_of=self.now).workspace
        with patch("opportunity_hunter.infrastructure.config.LLMSettings.from_environment",
                   return_value=LLMSettings(api_key=SecretStr("test-key"))):
            with patch("opportunity_hunter.infrastructure.drafting.genai.Client") as client:
                with self.assertRaises(ConsentRequiredError):
                    self.first.generate_application_draft(workspace.id, as_of=self.now, use_model=True)
                client.assert_not_called()

    def test_anonymous_demo_consent_is_also_bound_to_its_account(self):
        demo_a, demo_b = AccountIdentity.demo(), AccountIdentity.demo()
        self.assertNotEqual(demo_a.profile_id, demo_b.profile_id)
        consent = ModelConsent.grant(profile_id=demo_a.profile_id, provider="gemini", model="test-model",
                                     purpose="document_profile", payload="same reviewed text")
        with self.assertRaises(ConsentRequiredError):
            require_consent(consent, profile_id=demo_b.profile_id, provider="gemini", model="test-model",
                            purpose="document_profile", payload="same reviewed text")
