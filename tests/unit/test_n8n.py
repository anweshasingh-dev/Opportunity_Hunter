"""Signed n8n delivery, timestamp checks and safe failure handling."""

import json
import unittest
from datetime import datetime, timezone

import httpx
from pydantic import ValidationError

from opportunity_hunter.infrastructure.n8n import (
    IDEMPOTENCY_HEADER,
    SIGNATURE_HEADER,
    TIMESTAMP_HEADER,
    N8NConfigurationError,
    N8NDeliveryError,
    N8NSettings,
    N8NWebhookSender,
    sign_webhook,
    verify_webhook_signature,
)


class N8NSignatureTests(unittest.TestCase):
    def test_signature_round_trip_and_tamper_detection(self) -> None:
        body = b'{"message":"exact approved payload"}'
        signature = sign_webhook("local-secret", "1790000000", body)
        self.assertTrue(signature.startswith("sha256="))
        now = datetime.fromtimestamp(1790000000, tz=timezone.utc)
        self.assertTrue(verify_webhook_signature(
            "local-secret", "1790000000", body, signature, now=now,
        ))
        self.assertFalse(verify_webhook_signature(
            "local-secret", "1790000000", body + b" ", signature, now=now,
        ))
        self.assertFalse(verify_webhook_signature(
            "wrong-secret", "1790000000", body, signature, now=now,
        ))
        self.assertFalse(verify_webhook_signature(
            "local-secret", "1790000000", body, signature,
            now=now.replace(year=2027),
        ))

    def test_settings_require_https_except_locally_and_reject_credentials(self) -> None:
        self.assertTrue(N8NSettings(
            webhook_url="https://n8n.example.org/webhook/reminders",
            secret="secret",
        ).enabled)
        self.assertTrue(N8NSettings(
            webhook_url="http://localhost:5678/webhook/reminders", secret="secret",
        ).enabled)
        with self.assertRaises(ValidationError):
            N8NSettings(webhook_url="http://n8n.example.org/webhook")
        with self.assertRaises(ValidationError):
            N8NSettings(webhook_url="https://user:pass@n8n.example.org/webhook")
        with self.assertRaises(ValidationError):
            N8NSettings(webhook_url="https://n8n.example.org/webhook#fragment")


class N8NSenderTests(unittest.TestCase):
    def payload(self) -> dict[str, object]:
        return {"message": "Exact approved reminder", "proposal_id": "reminder-1"}

    def test_sender_signs_exact_body_and_sends_idempotency_header(self) -> None:
        requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return httpx.Response(202, json={"ok": True})

        sender = N8NWebhookSender(
            N8NSettings(
                webhook_url="https://n8n.example.org/webhook/reminders",
                secret="local-secret",
            ),
            transport=httpx.MockTransport(handler),
        )
        now = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)
        sender.send(payload=self.payload(), idempotency_key="reminder-key-1", now=now)
        self.assertEqual(len(requests), 1)
        request = requests[0]
        body = request.content
        timestamp = request.headers[TIMESTAMP_HEADER]
        signature = request.headers[SIGNATURE_HEADER]
        self.assertTrue(verify_webhook_signature(
            "local-secret", timestamp, body, signature, now=now,
        ))
        self.assertEqual(request.headers[IDEMPOTENCY_HEADER], "reminder-key-1")
        self.assertEqual(json.loads(body)["message"], "Exact approved reminder")
        self.assertEqual(request.url.scheme, "https")

    def test_non_success_and_network_failure_are_safe_and_not_retried(self) -> None:
        calls = 0

        def rejected(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(500, text="secret response body must not leak")

        sender = N8NWebhookSender(
            N8NSettings(webhook_url="https://n8n.example.org/hook", secret="local-secret"),
            transport=httpx.MockTransport(rejected),
        )
        with self.assertRaisesRegex(N8NDeliveryError, "HTTP 500") as context:
            sender.send(payload=self.payload(), idempotency_key="key")
        self.assertNotIn("secret response body", str(context.exception))
        self.assertEqual(calls, 1)

        def broken(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("network down", request=request)

        sender = N8NWebhookSender(
            N8NSettings(webhook_url="https://n8n.example.org/hook", secret="local-secret"),
            transport=httpx.MockTransport(broken),
        )
        with self.assertRaisesRegex(N8NDeliveryError, "could not be reached"):
            sender.send(payload=self.payload(), idempotency_key="key")

    def test_missing_configuration_refuses_to_send(self) -> None:
        sender = N8NWebhookSender(N8NSettings())
        with self.assertRaisesRegex(N8NConfigurationError, "not configured"):
            sender.send(payload=self.payload(), idempotency_key="key")
        sender = N8NWebhookSender(N8NSettings(
            webhook_url="https://n8n.example.org/hook", secret="",
        ))
        with self.assertRaisesRegex(N8NConfigurationError, "N8N_WEBHOOK_SECRET"):
            sender.send(payload=self.payload(), idempotency_key="key")
