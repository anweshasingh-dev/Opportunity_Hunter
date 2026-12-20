"""Contract tests for Gemini-assisted document profile & preference extraction."""

import json
from opportunity_hunter.application.privacy import ModelConsent
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from google.genai import errors, types
from pydantic import SecretStr

from opportunity_hunter.domain.models.opportunity import CommunicationLoad, OpportunityType
from opportunity_hunter.domain.models.preferences import WorkModePreference
from opportunity_hunter.domain.models.profile import ProfileField
from opportunity_hunter.infrastructure.config import LLMSettings
from opportunity_hunter.infrastructure.document_llm import (
    GeminiDocumentProfiler,
    propose_document_bundle,
)
from opportunity_hunter.infrastructure.documents import extract_document

CLIENT = "opportunity_hunter.infrastructure.document_llm.genai.Client"


class DocumentLLMTests(unittest.TestCase):
    @staticmethod
    def settings(**changes) -> LLMSettings:
        return LLMSettings(api_key=SecretStr("doc-test-key-never-print"), **changes)

    @staticmethod
    def sample_docs():
        resume = extract_document(
            file_name="resume.txt",
            data=(
                "Ananya Patel\n"
                "Bengaluru, India\n"
                "B.Tech in Artificial Intelligence, graduating 2027.\n"
                "Built ML APIs using Python, PyTorch, and Docker over 6 months internship.\n"
                "Looking for remote internships or hackathons, up to 20 hours per week.\n"
            ).encode("utf-8"),
            media_type="text/plain",
        )
        return (resume,)

    def test_gemini_extracts_verified_fields_and_drops_unsupported_quotes(self) -> None:
        payload = {
            "display_name": "Ananya Patel",
            "display_name_quote": "Ananya Patel",
            "goals": ["internships", "hackathons"],
            "goals_quotes": ["Looking for remote internships or hackathons"],
            "country": {
                "value": "India",
                "quote": "Bengaluru, India",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "education_level": {
                "value": "undergraduate",
                "quote": "B.Tech in Artificial Intelligence, graduating 2027.",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "field_of_study": {
                "value": "Artificial Intelligence",
                "quote": "B.Tech in Artificial Intelligence, graduating 2027.",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "graduation_year": {
                "value": 2027,
                "quote": "graduating 2027.",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "marks_percentage": {
                "value": 95.0,
                "quote": "THIS QUOTE DOES NOT EXIST IN DOCUMENT",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "experience_months": {
                "value": 6,
                "quote": "6 months internship.",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "skills": {
                "value": ["Python", "PyTorch", "Docker"],
                "quote": "Python, PyTorch, and Docker",
                "file_name": "resume.txt",
                "page_number": 1,
            },
            "preferences": {
                "priority_categories": ["internship", "hackathon"],
                "work_mode": "remote",
                "min_hours_per_week": None,
                "max_hours_per_week": 20,
                "meeting_load": "unspecified",
                "summary_notes": "Remote internships or hackathons, up to 20 hours per week.",
                "evidence_quotes": ["Looking for remote internships or hackathons, up to 20 hours per week."],
            },
        }
        response = SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)],
            text=json.dumps(payload),
        )
        with patch(CLIENT) as factory:
            client = factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = response
            profiler = GeminiDocumentProfiler(self.settings())
            docs = self.sample_docs()
            consent = ModelConsent.grant(profile_id="student-demo", provider=profiler.settings.provider,
                model=profiler.settings.model, purpose="document_profile", payload=profiler._build_payload(docs)[0])
            bundle = profiler.extract(docs, consent=consent)
            config = client.models.generate_content.call_args.kwargs["config"]
            self.assertEqual(config.response_mime_type, "application/json")
            self.assertTrue(config.automatic_function_calling.disable)

        self.assertEqual(bundle.display_name, "Ananya Patel")
        self.assertEqual(bundle.goals, ("internships", "hackathons"))
        fields = {item.field: item for item in bundle.proposals}
        self.assertEqual(fields[ProfileField.COUNTRY].proposed_value, "India")
        self.assertEqual(fields[ProfileField.EDUCATION_LEVEL].proposed_value, "undergraduate")
        self.assertEqual(fields[ProfileField.EXPERIENCE_MONTHS].proposed_value, 6)
        self.assertEqual(fields[ProfileField.SKILLS].proposed_value, ("Python", "PyTorch", "Docker"))
        self.assertNotIn(ProfileField.MARKS_PERCENTAGE, fields)
        self.assertTrue(any("excluded" in note for note in bundle.notes))
        assert bundle.preferences is not None
        self.assertEqual(bundle.preferences.work_mode, WorkModePreference.REMOTE)
        self.assertEqual(bundle.preferences.max_hours_per_week, 20)
        # Mentioning categories does not establish a confirmed priority order.
        self.assertEqual(bundle.preferences.priority_categories, ())

    def test_falls_back_safely_when_key_missing_or_sdk_errors(self) -> None:
        docs = self.sample_docs()
        offline = propose_document_bundle(docs, settings=LLMSettings())
        self.assertEqual(offline.engine, "Local deterministic parser")
        self.assertEqual(offline.display_name, "Ananya Patel")
        assert offline.preferences is not None
        self.assertEqual(offline.preferences.work_mode, WorkModePreference.REMOTE)

        with patch(CLIENT) as factory:
            factory.return_value.__enter__.return_value.models.generate_content.side_effect = (
                errors.ClientError(429, {"error": {"message": "doc-test-key-never-print", "status": "RESOURCE_EXHAUSTED"}})
            )
            profiler = GeminiDocumentProfiler(self.settings())
            consent = ModelConsent.grant(profile_id="student-demo", provider=profiler.settings.provider,
                model=profiler.settings.model, purpose="document_profile", payload=profiler._build_payload(docs)[0])
            fallback = propose_document_bundle(docs, settings=self.settings(), use_model=True, consent=consent)
            self.assertEqual(fallback.engine, "Local deterministic parser")
            self.assertFalse(any("doc-test-key-never-print" in note for note in fallback.notes))
            self.assertTrue(any("Local parser used instead" in note for note in fallback.notes))
