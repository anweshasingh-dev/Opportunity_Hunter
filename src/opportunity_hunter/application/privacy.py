"""Explicit, short-lived permission for a specific private model request."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
from uuid import uuid4

POLICY_VERSION = "ai-sharing-v1"

class ConsentRequiredError(ValueError):
    pass

def payload_digest(payload: str) -> str:
    return sha256(payload.encode("utf-8")).hexdigest()

@dataclass(frozen=True)
class ModelConsent:
    id: str
    profile_id: str
    provider: str
    model: str
    purpose: str
    payload_hash: str
    approved_at: datetime
    policy_version: str = POLICY_VERSION

    @classmethod
    def grant(cls, *, profile_id: str, provider: str, model: str, purpose: str, payload: str) -> "ModelConsent":
        return cls(str(uuid4()), profile_id, provider, model, purpose, payload_digest(payload), datetime.now(timezone.utc))

def require_consent(consent: ModelConsent | None, *, profile_id: str, provider: str,
                    model: str, purpose: str, payload: str) -> ModelConsent:
    if not isinstance(consent, ModelConsent):
        raise ConsentRequiredError("Review the text and explicitly consent before using Gemini.")
    now = datetime.now(timezone.utc)
    if (consent.profile_id != profile_id or consent.provider != provider or consent.model != model
        or consent.purpose != purpose or consent.payload_hash != payload_digest(payload)
        or consent.policy_version != POLICY_VERSION
        or not re.fullmatch(r"[a-f0-9]{64}", consent.payload_hash)
        or consent.approved_at.tzinfo is None
        or not timedelta(0) <= now - consent.approved_at <= timedelta(minutes=15)):
        raise ConsentRequiredError("The sharing approval is outdated or does not match this account and text. Review it again.")
    return consent
