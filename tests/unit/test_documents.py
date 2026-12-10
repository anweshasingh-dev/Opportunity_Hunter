"""Document text extraction, OCR routing and evidence-confirmed profile updates."""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path

from pydantic import ValidationError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from opportunity_hunter.application.profiles import ProfileService
from opportunity_hunter.domain.models.document import (
    DocumentBundleConfirmation,
    DocumentExtraction,
    DocumentFieldConfirmation,
    DocumentPage,
    DocumentText,
    ProposedProfileField,
    quote_supported,
)
from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.domain.models.preferences import WorkModePreference
from opportunity_hunter.domain.models.profile import EvidenceType, ProfileField, VerificationState
from opportunity_hunter.infrastructure.documents import (
    DocumentExtractionError,
    extract_document,
    propose_document_bundle_deterministic,
    propose_profile_fields,
)
from opportunity_hunter.infrastructure.persistence.activity_repository import SQLiteActivityRepository
from opportunity_hunter.infrastructure.persistence.database import Database
from opportunity_hunter.infrastructure.persistence.profile_repository import SQLiteProfileRepository
from tests.support import fixtures


def text_pdf(text: str) -> bytes:
    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    fonts = DictionaryObject({NameObject("/F1"): writer._add_object(font)})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): writer._add_object(fonts),
    })
    content = DecodedStreamObject()
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    content.set_data(f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(content)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


class FakeOcr:
    def __init__(self, text: str) -> None:
        self.text = text
        self.calls = 0

    def text_from_image(self, image_bytes: bytes) -> str:
        self.calls += 1
        return self.text


RESUME = """Asha Demo
Country: India
Skills: Python, SQL, Git
Education: Bachelor of Technology in Computer Science
Graduated 2027
Marks: 82%
6 months of work experience
Available 20 hours per week
Research interests: machine learning, NLP
"""


class DocumentExtractionTests(unittest.TestCase):
    def test_text_document_proposals_have_literal_quotes(self) -> None:
        document = extract_document(
            file_name="resume.txt", data=RESUME.encode(), media_type="text/plain",
        )
        extraction = propose_profile_fields(document)
        fields = {item.field: item for item in extraction.proposals}
        self.assertEqual(fields[ProfileField.COUNTRY].proposed_value, "India")
        self.assertEqual(fields[ProfileField.SKILLS].proposed_value, ("Python", "SQL", "Git"))
        self.assertEqual(fields[ProfileField.EDUCATION_LEVEL].proposed_value, "undergraduate")
        self.assertEqual(fields[ProfileField.GRADUATION_YEAR].proposed_value, 2027)
        self.assertEqual(fields[ProfileField.MARKS_PERCENTAGE].proposed_value, 82.0)
        self.assertEqual(fields[ProfileField.EXPERIENCE_MONTHS].proposed_value, 6)
        self.assertEqual(fields[ProfileField.HOURS_PER_WEEK].proposed_value, 20)
        for proposal in extraction.proposals:
            page = document.page_for(proposal.page_number)
            assert page is not None
            self.assertTrue(quote_supported(proposal.quote, page.text))

    def test_pdf_text_layer_is_used_before_ocr(self) -> None:
        data = text_pdf("Country: Canada\nSkills: Python, Go")
        ocr = FakeOcr("OCR should not be used")
        document = extract_document(
            file_name="resume.pdf", data=data, media_type="application/pdf", ocr=ocr,
        )
        self.assertIn("Canada", document.full_text)
        self.assertFalse(document.ocr_used)
        self.assertEqual(ocr.calls, 0)

    def test_scanned_pdf_routes_through_ocr_adapter(self) -> None:
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        output = BytesIO()
        writer.write(output)
        ocr = FakeOcr("Country: Kenya\nSkills: Python")
        document = extract_document(
            file_name="scan.pdf", data=output.getvalue(),
            media_type="application/pdf", ocr=ocr,
        )
        self.assertTrue(document.ocr_used)
        self.assertGreaterEqual(ocr.calls, 1)
        self.assertIn("Kenya", document.full_text)

    def test_empty_ocr_is_a_safe_failure(self) -> None:
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        output = BytesIO()
        writer.write(output)
        with self.assertRaisesRegex(DocumentExtractionError, "OCR found no readable text"):
            extract_document(
                file_name="scan.pdf", data=output.getvalue(),
                media_type="application/pdf", ocr=FakeOcr(""),
            )

    def test_unsupported_or_oversized_files_are_rejected(self) -> None:
        with self.assertRaisesRegex(DocumentExtractionError, "Supported documents"):
            extract_document(file_name="resume.exe", data=b"x", media_type="application/octet-stream")
        with self.assertRaisesRegex(DocumentExtractionError, "10 MB"):
            extract_document(
                file_name="resume.txt", data=b"x" * (10 * 1024 * 1024 + 1),
                media_type="text/plain",
            )

    def test_quote_that_does_not_appear_is_rejected_by_the_model(self) -> None:
        document = DocumentText.build(
            file_name="resume.txt", media_type="text/plain", size_bytes=10,
            content_hash="a" * 64,
            pages=(DocumentPage(page_number=1, text="Skills: Python"),),
            extracted_at=datetime.now(timezone.utc),
        )
        with self.assertRaisesRegex(ValidationError, "not supported"):
            DocumentExtraction(
                document=document,
                proposals=(
                    ProposedProfileField(
                        field=ProfileField.SKILLS, proposed_value=("Python",),
                        quote="Skills: Rust", page_number=1, method="test",
                    ),
                ),
            )

    def test_apply_document_fields_requires_confirmation_and_persists_evidence(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = Database(Path(directory.name) / "document.db")
        database.initialize()
        fixture = fixtures()
        as_of = datetime.fromisoformat("2026-11-28T20:30:00+05:30")
        document = extract_document(
            file_name="resume.txt", data=RESUME.encode(), media_type="text/plain",
        )
        extraction = propose_profile_fields(document)
        proposals = {item.field: item for item in extraction.proposals}
        confirmations = tuple(
            DocumentFieldConfirmation(
                field=field, value=proposals[field].proposed_value,
                quote=proposals[field].quote, page_number=proposals[field].page_number,
            )
            for field in (ProfileField.SKILLS, ProfileField.HOURS_PER_WEEK)
        )
        with database.transaction() as connection:
            profiles = SQLiteProfileRepository(connection)
            profiles.save(fixture.profile)
            service = ProfileService(profiles, SQLiteActivityRepository(connection))
            with self.assertRaisesRegex(ValueError, "Confirm"):
                service.apply_document_fields(
                    fixture.profile.id, expected_version=1, document=document,
                    confirmations=confirmations, confirmed=False,
                    as_of=as_of, now=as_of,
                )
            updated = service.apply_document_fields(
                fixture.profile.id, expected_version=1, document=document,
                confirmations=confirmations, confirmed=True,
                as_of=as_of, now=as_of,
            )
            self.assertEqual(updated.version, 2)
            skills = updated.fact_for(ProfileField.SKILLS)
            self.assertIsNotNone(skills)
            assert skills is not None
            self.assertEqual(skills.evidence_type, EvidenceType.DOCUMENT)
            self.assertEqual(skills.evidence_quote, proposals[ProfileField.SKILLS].quote)
            hours = updated.fact_for(ProfileField.HOURS_PER_WEEK)
            assert hours is not None
            self.assertEqual(hours.value, 20)
            self.assertEqual(hours.evidence_type, EvidenceType.DOCUMENT)
            self.assertEqual(hours.verification, VerificationState.VERIFIED)
            self.assertIn("document:", hours.evidence_ref)
            # Re-applying the same confirmed values is idempotent.
            unchanged = service.apply_document_fields(
                fixture.profile.id, expected_version=2, document=document,
                confirmations=confirmations, confirmed=True,
                as_of=as_of + timedelta(minutes=1), now=as_of + timedelta(minutes=1),
            )
            self.assertEqual(unchanged.version, 2)

    def test_resume_headings_without_colons_and_multi_doc_bundle(self) -> None:
        resume_doc = extract_document(
            file_name="resume.txt",
            data=(
                "Rohan Verma\n"
                "EDUCATION\n"
                "Bachelor of Technology in Computer Science\n"
                "Expected 2027\n\n"
                "SKILLS\n"
                "Python, FastAPI, SQL\n"
            ).encode("utf-8"),
            media_type="text/plain",
        )
        notes_doc = extract_document(
            file_name="notes.txt",
            data=(
                "Objective: Seeking internships first and research conferences.\n"
                "Remote preferred. 15-20 hours per week. Lower meeting load.\n"
            ).encode("utf-8"),
            media_type="text/plain",
        )
        bundle = propose_document_bundle_deterministic((resume_doc, notes_doc))
        self.assertEqual(bundle.display_name, "Rohan Verma")
        self.assertIn("internships", bundle.goals)
        fields = {item.field: item for item in bundle.proposals}
        self.assertEqual(fields[ProfileField.EDUCATION_LEVEL].proposed_value, "undergraduate")
        self.assertEqual(fields[ProfileField.FIELD_OF_STUDY].proposed_value, "Computer Science")
        self.assertEqual(fields[ProfileField.SKILLS].proposed_value, ("Python", "FastAPI", "SQL"))
        self.assertEqual(fields[ProfileField.GRADUATION_YEAR].proposed_value, 2027)
        self.assertIsNotNone(bundle.preferences)
        assert bundle.preferences is not None
        self.assertEqual(bundle.preferences.priority_categories, (OpportunityType.INTERNSHIP,))
        self.assertEqual(bundle.preferences.work_mode, WorkModePreference.REMOTE)
        self.assertEqual(bundle.preferences.min_hours_per_week, 15)
        self.assertEqual(bundle.preferences.max_hours_per_week, 20)
        self.assertEqual(bundle.preferences.meeting_load, CommunicationLoad.LOW)

    def test_apply_document_bundle_updates_name_goals_and_multi_doc_facts(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        database = Database(Path(directory.name) / "bundle.db")
        database.initialize()
        fixture = fixtures()
        as_of = datetime.fromisoformat("2026-11-28T20:30:00+05:30")
        resume_doc = extract_document(
            file_name="resume.txt",
            data="Rohan Verma\nSKILLS\nPython, Go\n".encode("utf-8"),
            media_type="text/plain",
        )
        transcript_doc = extract_document(
            file_name="transcript.txt",
            data="Marks: 88%\n".encode("utf-8"),
            media_type="text/plain",
        )
        bundle = propose_document_bundle_deterministic((resume_doc, transcript_doc))
        confirmations = tuple(
            DocumentBundleConfirmation(
                file_name=item.file_name,
                content_hash=item.content_hash,
                field=item.field,
                value=item.proposed_value,
                quote=item.quote,
                page_number=item.page_number,
            )
            for item in bundle.proposals
        )
        with database.transaction() as connection:
            profiles = SQLiteProfileRepository(connection)
            profiles.save(fixture.profile)
            service = ProfileService(profiles, SQLiteActivityRepository(connection))
            updated = service.apply_document_bundle(
                fixture.profile.id,
                expected_version=1,
                documents=(resume_doc, transcript_doc),
                confirmations=confirmations,
                display_name="Rohan Verma",
                goals=("internships", "hackathons"),
                confirmed=True,
                as_of=as_of,
                now=as_of,
            )
            self.assertEqual(updated.display_name, "Rohan Verma")
            self.assertEqual(updated.goals, ("internships", "hackathons"))
            marks = updated.fact_for(ProfileField.MARKS_PERCENTAGE)
            assert marks is not None
            self.assertEqual(marks.value, 88.0)
            self.assertEqual(marks.evidence_type, EvidenceType.DOCUMENT)


class DocumentModelTests(unittest.TestCase):
    def test_document_hash_and_page_lookup(self) -> None:
        document = DocumentText.build(
            file_name="resume.txt", media_type="text/plain", size_bytes=5,
            content_hash="b" * 64,
            pages=(DocumentPage(page_number=1, text="Skills: Python"),),
            extracted_at=datetime.now(timezone.utc),
        )
        self.assertEqual(document.full_text, "Skills: Python")
        page = document.page_for(1)
        self.assertIsNotNone(page)
        assert page is not None
        self.assertEqual(page.text, "Skills: Python")
        self.assertIsNone(document.page_for(2))
