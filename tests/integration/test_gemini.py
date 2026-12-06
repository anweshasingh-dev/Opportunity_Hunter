"""Sanitized SDK response contracts and request limits, with no network access."""

import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from google.genai import errors, types
from pydantic import SecretStr

from opportunity_hunter.application.extraction import ExtractionError
from opportunity_hunter.infrastructure.config import LLMSettings
from opportunity_hunter.infrastructure.gemini import GeminiOpportunityExtractor
from opportunity_hunter.domain.models.opportunity import OpportunityType
from tests.unit.test_extraction import sample_extraction, sample_source

CLIENT = "opportunity_hunter.infrastructure.gemini.genai.Client"


class GeminiAdapterTests(unittest.TestCase):
    def settings(self, **changes) -> LLMSettings:
        return LLMSettings(api_key=SecretStr("test-key-never-print"), **changes)

    @staticmethod
    def response(**changes):
        payload = {
            "candidates": [SimpleNamespace(finish_reason=types.FinishReason.STOP)],
            "text": sample_extraction().opportunity.model_dump_json(),
            "usage_metadata": SimpleNamespace(
                prompt_token_count=100, candidates_token_count=50, thoughts_token_count=10,
            ),
        }
        payload.update(changes)
        return SimpleNamespace(**payload)

    def test_request_is_structured_bounded_and_has_no_tools_or_profile(self) -> None:
        with patch(CLIENT) as factory:
            client = factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = self.response()
            result = GeminiOpportunityExtractor(self.settings()).extract(
                sample_source(), expected_category=OpportunityType.LEARNING,
            )
            arguments = client.models.generate_content.call_args.kwargs
            config = arguments["config"]
            prompt = json.loads(arguments["contents"])
            self.assertEqual(config.response_mime_type, "application/json")
            self.assertEqual(config.max_output_tokens, 2048)
            self.assertIsNone(config.tools)
            self.assertIsNone(config.thinking_config)
            self.assertTrue(config.automatic_function_calling.disable)
            self.assertEqual(factory.call_args.kwargs["http_options"].retry_options.attempts, 1)
            self.assertNotIn("test-key-never-print", arguments["contents"])
            self.assertEqual(prompt["expected_category"], "learning")
            self.assertNotIn("profile", prompt)
            self.assertEqual(result.output_tokens, 60)
            self.assertAlmostEqual(result.estimated_cost_usd or 0, 0.00018)

    def test_input_and_cost_budgets_block_before_client_creation(self) -> None:
        for settings in [
            self.settings(max_input_bytes=1000),
            self.settings(max_cost_per_run=0.000001),
        ]:
            source = sample_source().model_copy(update={"text": "Public source text. " * 100})
            with self.subTest(settings=settings.model), patch(CLIENT) as factory:
                with self.assertRaises(ExtractionError):
                    GeminiOpportunityExtractor(settings).extract(source)
                factory.assert_not_called()

    def test_missing_key_and_unpriced_models_fail_before_network(self) -> None:
        with patch(CLIENT) as factory:
            for settings in [LLMSettings(), self.settings(model="unpriced-model")]:
                with self.assertRaises(ExtractionError):
                    GeminiOpportunityExtractor(settings)
            factory.assert_not_called()

    def test_truncated_empty_and_malformed_outputs_are_not_accepted(self) -> None:
        responses = [
            self.response(candidates=[SimpleNamespace(finish_reason=types.FinishReason.MAX_TOKENS)]),
            self.response(candidates=[]), self.response(text=""),
            self.response(text='{"title":"not-the-expected-schema"}'),
        ]
        for response in responses:
            with self.subTest(response=response), patch(CLIENT) as factory:
                factory.return_value.__enter__.return_value.models.generate_content.return_value = response
                with self.assertRaises(ExtractionError):
                    GeminiOpportunityExtractor(self.settings()).extract(sample_source())

    def test_sdk_errors_do_not_expose_secrets_or_retry(self) -> None:
        failures = [
            errors.ClientError(429, {"error": {"message": "test-key-never-print", "status": "RESOURCE_EXHAUSTED"}}),
            errors.ClientError(403, {"error": {"message": "test-key-never-print", "status": "PERMISSION_DENIED"}}),
            RuntimeError("test-key-never-print"),
        ]
        for error in failures:
            with self.subTest(error=type(error).__name__), patch(CLIENT) as factory:
                generate = factory.return_value.__enter__.return_value.models.generate_content
                generate.side_effect = error
                with self.assertRaises(ExtractionError) as failure:
                    GeminiOpportunityExtractor(self.settings()).extract(sample_source())
                self.assertNotIn("test-key-never-print", str(failure.exception))
                self.assertEqual(generate.call_count, 1)
