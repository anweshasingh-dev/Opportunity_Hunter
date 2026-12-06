"""Evidence checks and local secret configuration run without network access."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from opportunity_hunter.application.extraction import ExtractionError, LiveExtractionService
from opportunity_hunter.domain.models.extraction import (
    EvidenceValue, EvidenceVerificationError, ExtractedOpportunity, ModelExtraction,
)
from opportunity_hunter.domain.models.opportunity import OpportunityType, SourceSnapshot
from opportunity_hunter.infrastructure.config import ConfigurationError, LLMSettings
from datetime import datetime, timezone


def sample_source() -> SourceSnapshot:
    return SourceSnapshot(
        id="public-sample", url="https://developers.google.com/machine-learning/crash-course",
        retrieved_at=datetime.now(timezone.utc),
        text="Google\nMachine Learning Crash Course\nLearn machine learning with exercises.\nRequires Python.",
    )


def sample_extraction() -> ModelExtraction:
    return ModelExtraction(
        opportunity=ExtractedOpportunity(
            title=EvidenceValue(value="Machine Learning Crash Course", quote="Machine Learning Crash Course"),
            provider=EvidenceValue(value="Google", quote="Google"),
            description=EvidenceValue(
                value="Learn machine learning with exercises.", quote="Learn machine learning with exercises.",
            ),
            category=OpportunityType.LEARNING, requirements=["Requires Python."], deadlines=[],
        ),
        provider="gemini", model="gemini-3.5-flash-lite", prompt_version="test-v1",
        input_tokens=100, output_tokens=50, estimated_cost_usd=0.000155,
    )


class ExtractionTests(unittest.TestCase):
    def test_preview_keeps_source_and_leaves_missing_deadlines_empty(self) -> None:
        source, extraction = sample_source(), sample_extraction()
        service = LiveExtractionService(Mock(fetch=Mock(return_value=source)),
                                        Mock(extract=Mock(return_value=extraction)))
        result = service.preview("google-ml-crash-course")
        self.assertEqual(result.source, source)
        self.assertEqual(result.extraction.opportunity.deadlines, [])

    def test_invented_value_with_real_quote_is_rejected(self) -> None:
        item = sample_extraction().opportunity
        payload = item.model_dump()
        payload["title"] = {"value": "Guaranteed paid internship", "quote": item.title.quote}
        with self.assertRaises(ValueError):
            ExtractedOpportunity.model_validate(payload).verify_against(sample_source().text)

    def test_verification_reason_is_field_specific_and_contains_no_model_text(self) -> None:
        item = sample_extraction().opportunity
        payload = item.model_dump()
        payload["title"] = {
            "value": "Private invented title",
            "quote": "Private invented title",
        }
        with self.assertRaises(EvidenceVerificationError) as failure:
            ExtractedOpportunity.model_validate(payload).verify_against(sample_source().text)
        self.assertEqual(failure.exception.code, "title_quote_not_in_source")
        self.assertEqual(
            str(failure.exception),
            "the extracted title quote was not found in the fetched page",
        )
        self.assertNotIn("Private invented title", str(failure.exception))

    def test_invented_deadline_fails_closed_without_returning_preview(self) -> None:
        extraction = sample_extraction()
        data = extraction.opportunity.model_dump()
        data["deadlines"] = ["Apply by 6 December 2026."]
        bad = ModelExtraction(
            opportunity=ExtractedOpportunity.model_validate(data), provider="fake", model="fake",
            prompt_version="v1", input_tokens=1, output_tokens=1, estimated_cost_usd=0,
        )
        service = LiveExtractionService(Mock(fetch=Mock(return_value=sample_source())),
                                        Mock(extract=Mock(return_value=bad)))
        with self.assertRaisesRegex(ExtractionError, "unsupported evidence"):
            service.preview("google-ml-crash-course")

    def test_secret_config_has_environment_precedence_and_no_interpolation(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / ".env"
            path.write_text("LLM_PROVIDER=gemini\nLLM_API_KEY=local-secret\n", encoding="utf-8")
            settings = LLMSettings.from_environment(path, environ={"LLM_API_KEY": "environment-secret"})
            self.assertEqual(settings.api_key.get_secret_value(), "environment-secret")
            self.assertNotIn("environment-secret", repr(settings))
            self.assertNotIn("local-secret", repr(settings))
            path.write_text("LLM_API_KEY=${DO_NOT_EXPAND}\n", encoding="utf-8")
            self.assertEqual(
                LLMSettings.from_environment(path, environ={}).api_key.get_secret_value(),
                "${DO_NOT_EXPAND}",
            )

    def test_missing_placeholder_and_invalid_budget_have_safe_results(self) -> None:
        self.assertFalse(LLMSettings.from_environment(None, environ={}).key_configured)
        settings = LLMSettings.from_environment(None, environ={"LLM_API_KEY": "PASTE_YOUR_KEY_HERE"})
        self.assertFalse(settings.key_configured)
        with self.assertRaises(ConfigurationError) as failure:
            LLMSettings.from_environment(None, environ={
                "LLM_API_KEY": "never-print-me", "LLM_MAX_COST_PER_RUN": "nan",
            })
        self.assertNotIn("never-print-me", str(failure.exception))
