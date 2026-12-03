"""Signed, approval-only n8n webhook delivery with no automatic retries."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
from typing import Mapping
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

SIGNATURE_HEADER = "X-Opportunity-Hunter-Signature"
TIMESTAMP_HEADER = "X-Opportunity-Hunter-Timestamp"
IDEMPOTENCY_HEADER = "Idempotency-Key"
DEFAULT_TOLERANCE_SECONDS = 300


class N8NConfigurationError(ValueError):
    pass


class N8NDeliveryError(RuntimeError):
    pass


class N8NSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    webhook_url: str = ""
    secret: SecretStr = SecretStr("")
    timeout_seconds: float = Field(default=10, ge=1, le=30, allow_inf_nan=False)

    @field_validator("webhook_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        value = value.strip()
        if not value:
            return ""
        parts = urlsplit(value)
        local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
        if parts.scheme not in {"https", "http"} or not parts.hostname:
            raise ValueError("the n8n webhook URL must be absolute HTTP(S)")
        if parts.scheme == "http" and not local:
            raise ValueError("the n8n webhook must use HTTPS unless it is local")
        if parts.username is not None or parts.password is not None:
            raise ValueError("the n8n webhook URL cannot contain credentials")
        if parts.fragment:
            raise ValueError("the n8n webhook URL cannot contain a fragment")
        return value

    @property
    def secret_configured(self) -> bool:
        secret = self.secret.get_secret_value().strip()
        return bool(secret) and not secret.lower().startswith(("paste_", "your_", "replace_"))

    @property
    def enabled(self) -> bool:
        return bool(self.webhook_url) and self.secret_configured

    @classmethod
    def from_environment(
        cls, env_file: Path | None = Path(".env"), *, environ: Mapping[str, str] | None = None,
    ) -> "N8NSettings":
        try:
            local = dotenv_values(env_file, interpolate=False, encoding="utf-8-sig") if env_file else {}
            values = {**local, **(os.environ if environ is None else environ)}
            return cls(
                webhook_url=(values.get("N8N_WEBHOOK_URL") or "").strip(),
                secret=SecretStr((values.get("N8N_WEBHOOK_SECRET") or "").strip()),
            )
        except (OSError, ValueError, ValidationError) as error:
            raise N8NConfigurationError(
                "Could not load the n8n webhook settings. Check N8N_WEBHOOK_URL and "
                "N8N_WEBHOOK_SECRET in your local .env file."
            ) from error


def sign_webhook(secret: str, timestamp: str | int, body: bytes) -> str:
    """HMAC-SHA256 over the Unix timestamp, a dot, then the exact body bytes."""
    if not secret:
        raise N8NConfigurationError("A webhook secret is required to sign a reminder.")
    message = f"{timestamp}.".encode("utf-8") + body
    return "sha256=" + hmac.new(
        secret.encode("utf-8"), message, hashlib.sha256,
    ).hexdigest()


def verify_webhook_signature(
    secret: str, timestamp: str | int, body: bytes, signature: str, *,
    tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
    now: datetime | None = None,
) -> bool:
    """Receiver-side helper; reject stale timestamps and compare in constant time."""
    if not secret or not signature.startswith("sha256="):
        return False
    try:
        sent_at = int(timestamp)
    except (TypeError, ValueError):
        return False
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() is None:
        raise ValueError("verification time must include a timezone")
    if abs(int(current.timestamp()) - sent_at) > tolerance_seconds:
        return False
    expected = sign_webhook(secret, timestamp, body)
    return hmac.compare_digest(expected, signature)


class N8NWebhookSender:
    """One explicit POST; failures are returned to the caller and never retried."""

    def __init__(
        self, settings: N8NSettings, *, transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.client = httpx.Client(
            timeout=settings.timeout_seconds,
            transport=transport,
            follow_redirects=False,
            headers={"User-Agent": "Opportunity-Hunter/0.1"},
        )

    def send(
        self, *, payload: dict[str, object], idempotency_key: str,
        now: datetime | None = None,
    ) -> None:
        if not self.settings.webhook_url:
            raise N8NConfigurationError(
                "n8n delivery is not configured. Approvals stay local until "
                "N8N_WEBHOOK_URL and N8N_WEBHOOK_SECRET are set."
            )
        if not self.settings.secret_configured:
            raise N8NConfigurationError(
                "N8N_WEBHOOK_SECRET is missing or still a placeholder. Approvals stay local."
            )
        body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        timestamp = str(int((now or datetime.now(timezone.utc)).timestamp()))
        secret = self.settings.secret.get_secret_value().strip()
        headers = {
            "Content-Type": "application/json",
            SIGNATURE_HEADER: sign_webhook(secret, timestamp, body),
            TIMESTAMP_HEADER: timestamp,
            IDEMPOTENCY_HEADER: idempotency_key,
            "X-Opportunity-Hunter-Event": "reminder.approved",
        }
        try:
            response = self.client.post(
                self.settings.webhook_url, content=body, headers=headers,
            )
        except httpx.HTTPError:
            raise N8NDeliveryError(
                "The n8n webhook could not be reached. The reminder remains approved locally; "
                "no automatic retry was made."
            ) from None
        if not 200 <= response.status_code < 300:
            raise N8NDeliveryError(
                f"The n8n webhook rejected the reminder with HTTP {response.status_code}. "
                "The reminder remains approved locally; no automatic retry was made."
            )
