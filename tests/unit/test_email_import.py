"""Email parsing, literal evidence and reviewed-import duplicate prevention."""

from tests.support_verification import verified_email_source

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from opportunity_hunter.application.email_imports import (
    EmailImportError,
    EmailImportService,
    reviewed_email_opportunity,
)
from opportunity_hunter.domain.models.email_import import EmailImportDecision, EmailSource
from opportunity_hunter.domain.models.opportunity import OpportunityType
from opportunity_hunter.infrastructure.email_import import (
    EmailParseError,
    parse_eml,
    propose_email_opportunity,
    source_from_paste,
)
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.evaluation_repository import (
    SQLiteEvaluationRepository,
)
from opportunity_hunter.infrastructure.persistence.opportunity_repository import (
    SQLiteOpportunityRepository,
)
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from tests.support import fixtures, opportunity_with

BODY = """Hello Asha,

The Example Foundation scholarship supports students who build public-interest software. The award covers tuition and a mentor.

Applicants must be currently enrolled students.
Applications close with this deadline.
Application deadline: 2026-12-06T23:59:00+05:30
Apply at https://example.org/scholarship

Regards,
Example Foundation
"""


def example_eml(*, body: str = BODY, date: str = "Mon, 30 Nov 2026 10:00:00 +0530") -> bytes:
    message = EmailMessage()
    message["Subject"] = "Re: Example Foundation scholarship"
    message["From"] = "Example Foundation <grants@example.org>"
    message["Date"] = date
    message.set_content(body)
    return message.as_bytes()


class EmailParsingTests(unittest.TestCase):
    def test_eml_and_paste_produce_the_same_review_model(self) -> None:
        parsed = parse_eml(example_eml(), file_name="scholarship.eml")
        pasted = source_from_paste(
            subject="Re: Example Foundation scholarship",
            sender="Example Foundation <grants@example.org>",
            received_at=parsed.received_at,
            body=BODY,
        )
        self.assertEqual(parsed, pasted)
        self.assertIn("https://example.org/scholarship", parsed.links)
        self.assertEqual(parsed.received_at.utcoffset(), timedelta(hours=5, minutes=30))
        self.assertIn("Subject: Re: Example Foundation scholarship", parsed.evidence_text)

    def test_html_body_is_converted_and_links_are_collected(self) -> None:
        message = EmailMessage()
        message["Subject"] = "Hackathon invitation"
        message["From"] = "Events <events@example.org>"
        message["Date"] = "Tue, 01 Dec 2026 08:00:00 +0000"
        message.set_content("<p>Build something useful with your team.</p><a href=\"https://example.org/hack\">Apply</a>", subtype="html")
        source = parse_eml(message.as_bytes(), file_name="hack.eml")
        self.assertIn("Build something useful", source.body)
        self.assertIn("https://example.org/hack", source.links)

    def test_missing_or_zoneless_date_fails_safely(self) -> None:
        message = EmailMessage()
        message["Subject"] = "No date"
        message["From"] = "Sender <sender@example.org>"
        message.set_content("Readable body")
        with self.assertRaisesRegex(EmailParseError, "Date header"):
            parse_eml(message.as_bytes(), file_name="missing.eml")
        with self.assertRaisesRegex(EmailParseError, "timezone"):
            parse_eml(example_eml(date="Mon, 30 Nov 2026 10:00:00"), file_name="naive.eml")

    def test_unsupported_or_oversized_content_is_rejected(self) -> None:
        with self.assertRaisesRegex(EmailParseError, "5 MB"):
            parse_eml(b"x" * (5 * 1024 * 1024 + 1), file_name="large.eml")
        with self.assertRaisesRegex(EmailParseError, ".eml"):
            parse_eml(b"x", file_name="message.txt")
        with self.assertRaisesRegex(EmailParseError, "timestamp"):
            source_from_paste(
                subject="Subject", sender="Sender", received_at=datetime(2026, 1, 1), body="Body",
            )

    def test_extraction_quotes_every_proposed_field(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        draft = propose_email_opportunity(source)
        self.assertEqual(draft.title, "Example Foundation scholarship")
        self.assertEqual(draft.provider, "Example Foundation")
        self.assertEqual(draft.category, OpportunityType.SCHOLARSHIP)
        self.assertEqual(draft.source_url, "https://example.org/scholarship")
        self.assertEqual(
            draft.deadline_quote,
            "Application deadline: 2026-12-06T23:59:00+05:30",
        )
        self.assertIn("Applicants must be currently enrolled students.", draft.requirement_quotes)
        for evidence in draft.evidence:
            self.assertIn(" ".join(evidence.quote.split()), " ".join(source.evidence_text.split()))

    def test_no_link_or_deadline_stays_explicitly_unknown(self) -> None:
        source = source_from_paste(
            subject="A general note",
            sender="Friend <friend@example.org>",
            received_at=datetime(2026, 11, 30, 9, tzinfo=timezone.utc),
            body="There is no application deadline in this message.",
        )
        draft = propose_email_opportunity(source)
        self.assertIsNone(draft.source_url)
        self.assertIsNone(draft.deadline_quote)
        self.assertIsNone(draft.category)


class EmailImportServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.database = Database(Path(self.directory.name) / "email.db")
        self.database.initialize()
        self.fixture = fixtures()
        self.as_of = datetime.fromisoformat("2026-11-28T20:30:00+05:30")
        with self.database.transaction() as connection:
            self.fixture.seed(
                SQLiteProfileRepository(connection), SQLiteOpportunityRepository(connection),
            )

    def service(self, connection) -> EmailImportService:
        return EmailImportService(
            SQLiteOpportunityRepository(connection),
            SQLiteProfileRepository(connection),
            SQLiteEvaluationRepository(connection),
            SQLiteActivityRepository(connection),
        )

    def decision(self, source: EmailSource, **updates: object) -> EmailImportDecision:
        draft = propose_email_opportunity(source)
        payload = {
            "confirmed": True,
            "title": draft.title,
            "provider": draft.provider,
            "category": draft.category or OpportunityType.SCHOLARSHIP,
            "description": draft.description,
            "source_url": draft.source_url or "https://example.org/scholarship",
            "deadline_quote": draft.deadline_quote,
            "requirement_quotes": draft.requirement_quotes,
        }
        payload.update(updates)
        return EmailImportDecision.model_validate(payload)

    def test_import_creates_once_and_is_idempotent(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        decision = self.decision(source)
        with self.database.transaction() as connection:
            service = self.service(connection)
            first = service.import_email(
                self.fixture.profile.id, source, decision,
                as_of=self.as_of, now=self.as_of,
            verified_source=verified_email_source(source),
                    )
            second = service.import_email(
                self.fixture.profile.id, source, decision,
                as_of=self.as_of, now=self.as_of + timedelta(minutes=1),
            verified_source=verified_email_source(source),
                     )
            self.assertTrue(first.created)
            self.assertTrue(first.changed)
            self.assertFalse(second.created)
            self.assertFalse(second.changed)
            self.assertEqual(first.opportunity_id, second.opportunity_id)
            opportunity = SQLiteOpportunityRepository(connection).get(first.opportunity_id)
            assert opportunity is not None
            self.assertEqual(opportunity.source.kind.value, "email")
            self.assertEqual(opportunity.deadline_policy.value, "fixed")
            self.assertIsNotNone(opportunity.primary_deadline)
            self.assertEqual(
                opportunity.unresolved_requirements, ()
                if opportunity.criteria else opportunity.unresolved_requirements,
            )
            self.assertIn("reviewed email", opportunity.import_note or "")
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0], 1,
            )
            events = SQLiteActivityRepository(connection).list(self.fixture.profile.id)
            self.assertEqual([event.kind.value for event in events], ["email_imported"])

    def test_newer_email_update_replaces_the_saved_snapshot(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        decision = self.decision(source)
        newer_body = BODY.replace("23:59:00+05:30", "22:00:00+05:30")
        newer = parse_eml(
            example_eml(body=newer_body, date="Tue, 01 Dec 2026 10:00:00 +0530"),
            file_name="update.eml",
        )
        with self.database.transaction() as connection:
            service = self.service(connection)
            first = service.import_email(
                self.fixture.profile.id, source, decision,
                as_of=self.as_of, now=self.as_of,
            verified_source=verified_email_source(source),
                    )
            update = service.import_email(
                self.fixture.profile.id, newer, self.decision(newer),
                as_of=self.as_of, now=self.as_of + timedelta(hours=1),
            verified_source=verified_email_source(newer),
                     )
            self.assertFalse(update.created)
            self.assertTrue(update.changed)
            repository = SQLiteOpportunityRepository(connection)
            current = repository.get(first.opportunity_id)
            assert current is not None
            self.assertEqual(current.source.retrieved_at, newer.received_at)
            self.assertIsNotNone(current.primary_deadline)
            assert current.primary_deadline is not None
            self.assertEqual(current.primary_deadline.at.minute, 0)
            self.assertEqual(
                connection.execute(
                    "SELECT COUNT(*) FROM source_snapshots WHERE opportunity_id=?",
                    (first.opportunity_id,),
                ).fetchone()[0],
                2,
            )

    def test_older_email_update_is_rejected(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        older = parse_eml(
            example_eml(body=BODY + "\nAn older update.", date="Sun, 29 Nov 2026 10:00:00 +0530"),
            file_name="older.eml",
        )
        with self.database.transaction() as connection:
            service = self.service(connection)
            service.import_email(
                self.fixture.profile.id, source, self.decision(source),
                as_of=self.as_of, now=self.as_of,
            verified_source=verified_email_source(source),
            )
            with self.assertRaisesRegex(EmailImportError, "newer or equally recent"):
                service.import_email(
                    self.fixture.profile.id, older, self.decision(older),
                    as_of=self.as_of, now=self.as_of + timedelta(minutes=1),
                verified_source=verified_email_source(older),
                )

    def test_official_page_url_collision_is_rejected(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        base = self.fixture.opportunities[0]
        official = opportunity_with(
            base,
            id="official-email-link",
            source={
                **base.source.model_dump(mode="json"),
                "id": "official-email-link-snapshot",
                "url": "https://example.org/scholarship",
            },
        )
        with self.database.transaction() as connection:
            SQLiteOpportunityRepository(connection).save(official)
            with self.assertRaisesRegex(EmailImportError, "official page"):
                self.service(connection).import_email(
                    self.fixture.profile.id, source, self.decision(source),
                    as_of=self.as_of, now=self.as_of,
                verified_source=verified_email_source(source),
                )

    def test_unconfirmed_or_unsupported_review_is_rejected(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        with self.assertRaisesRegex(EmailImportError, "confirm"):
            reviewed_email_opportunity(
                source, self.decision(source, confirmed=False), now=self.as_of,
            verified_source=verified_email_source(source),
            )
        with self.assertRaisesRegex(EmailImportError, "not supported"):
            reviewed_email_opportunity(
                source, self.decision(source, requirement_quotes=("Applicants must be 30.",)),
                now=self.as_of,
            verified_source=verified_email_source(source),
            )

    def test_imported_listing_has_email_provenance_without_a_claimed_source_review(self) -> None:
        source = parse_eml(example_eml(), file_name="scholarship.eml")
        opportunity = reviewed_email_opportunity(
            source, self.decision(source), now=self.as_of,
        verified_source=verified_email_source(source),
                      )
        self.assertEqual(opportunity.source.kind.value, "email")
        self.assertIsNone(opportunity.source_review)
        self.assertIsNotNone(opportunity.verified_official_source)
        self.assertIn("checked", (opportunity.import_note or "").lower())
        self.assertTrue(opportunity.primary_deadline)
        self.assertIn("Example Foundation scholarship", opportunity.source.text)
