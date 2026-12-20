"""Gemini drafting-selection adapter contracts, without network access."""

import unittest
import json
from opportunity_hunter.application.privacy import ModelConsent
from types import SimpleNamespace
from unittest.mock import patch

from google.genai import types
from pydantic import SecretStr

from opportunity_hunter.application.drafting import DraftingError
from opportunity_hunter.domain.models.draft import (
    DraftFact,
    DraftRequest,
    DraftRequirement,
)
from opportunity_hunter.domain.models.profile import EvidenceType, ProfileField
from opportunity_hunter.infrastructure.config import LLMSettings
from opportunity_hunter.infrastructure.drafting import GeminiDraftingAdapter

CLIENT = "opportunity_hunter.infrastructure.drafting.genai.Client"


def drafting_request() -> DraftRequest:
    return DraftRequest(
        workspace_id="workspace-1",
        profile_id="profile-1",
        profile_version=1,
        opportunity_id="opportunity-1",
        opportunity_title="Example internship",
        snapshot_id="snapshot-1",
        facts=(DraftFact(
            id="fact-skills",
            field=ProfileField.SKILLS,
            value=("Python", "SQL"),
            evidence_type=EvidenceType.SYNTHETIC,
            evidence_ref="fixture:test#skills",
        ),),
        requirements=(DraftRequirement(
            id="requirement-skills",
            label="Skills",
            source_excerpt="Applicants need Python.",
            profile_field=ProfileField.SKILLS,
        ),),
    )


def generate_with_consent(adapter, request):
    consent = ModelConsent.grant(profile_id=request.profile_id, provider=adapter.settings.provider,
        model=adapter.settings.model, purpose="application_draft",
        payload=json.dumps(request.model_dump(mode="json"), ensure_ascii=False))
    return adapter.generate(request, consent=consent)


class GeminiDraftingAdapterTests(unittest.TestCase):
    @staticmethod
    def settings(**changes) -> LLMSettings:
        return LLMSettings(api_key=SecretStr("draft-test-key-never-print"), **changes)

    @staticmethod
    def response(text: str = '{"selections":[{"requirement_id":"requirement-skills",'
                                    '"fact_ids":["fact-skills"]}]}'):
        return SimpleNamespace(
            candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)],
            text=text,
        )

    def test_request_is_bounded_structured_and_has_no_tools(self) -> None:
        with patch(CLIENT) as factory:
            client = factory.return_value.__enter__.return_value
            client.models.generate_content.return_value = self.response()
            result = generate_with_consent(GeminiDraftingAdapter(self.settings()), drafting_request())
            arguments = client.models.generate_content.call_args.kwargs
            config = arguments["config"]
            self.assertEqual(config.response_mime_type, "application/json")
            self.assertIsNone(config.tools)
            self.assertTrue(config.automatic_function_calling.disable)
            self.assertEqual(factory.call_args.kwargs["http_options"].retry_options.attempts, 1)
            self.assertNotIn("draft-test-key-never-print", arguments["contents"])
            self.assertEqual(result.selections[0].fact_ids, ("fact-skills",))

    def test_missing_key_and_budget_fail_before_client_creation(self) -> None:
        with patch(CLIENT) as factory:
            with self.assertRaises(DraftingError):
                GeminiDraftingAdapter(LLMSettings())
            with self.assertRaises(DraftingError):
                generate_with_consent(GeminiDraftingAdapter(self.settings(max_input_bytes=1000)), drafting_request())
            factory.assert_not_called()

    def test_incomplete_and_malformed_outputs_are_rejected(self) -> None:
        responses = [
            SimpleNamespace(
                candidates=[SimpleNamespace(finish_reason=types.FinishReason.MAX_TOKENS)],
                text='{"selections":[]}',
            ),
            self.response(""),
            self.response('{"wrong":"shape"}'),
        ]
        for response in responses:
            with self.subTest(response=response), patch(CLIENT) as factory:
                factory.return_value.__enter__.return_value.models.generate_content.return_value = response
                with self.assertRaises(DraftingError):
                    generate_with_consent(GeminiDraftingAdapter(self.settings()), drafting_request())
