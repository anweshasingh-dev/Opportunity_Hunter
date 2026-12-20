"""Server-derived identities and separate SQLite workspaces for each account."""
from __future__ import annotations
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any, Mapping
if TYPE_CHECKING:
    from opportunity_hunter.infrastructure.web_store import WebSettings
from uuid import uuid4

@dataclass(frozen=True)
class AccountIdentity:
    key: str
    display_name: str = "Your profile"
    is_demo: bool = False

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-f0-9]{64}", self.key):
            raise ValueError("Invalid account identity.")

    @classmethod
    def from_claims(cls, claims: Mapping[str, Any]) -> "AccountIdentity":
        # Claims come exclusively from Streamlit's verified OIDC identity cookie.
        issuer, subject, expiry = claims.get("iss"), claims.get("sub"), claims.get("exp")
        if (claims.get("is_logged_in") is not True
            or not isinstance(issuer, str) or not issuer.strip()
            or not isinstance(subject, str) or not subject.strip()
            or not isinstance(expiry, (int, float)) or isinstance(expiry, bool) or not math.isfinite(expiry)
            or expiry <= datetime.now(timezone.utc).timestamp()):
            raise ValueError("Sign in again to open your private workspace.")
        key = sha256(json.dumps(["oidc", issuer, subject], separators=(",", ":")).encode()).hexdigest()
        name = claims.get("name")
        return cls(key, name.strip()[:120] if isinstance(name, str) and name.strip() else "Your profile")

    @classmethod
    def demo(cls) -> "AccountIdentity":
        return cls(sha256(("demo:" + str(uuid4())).encode()).hexdigest(), "Demo applicant", True)

    @property
    def profile_id(self) -> str:
        return "account-" + self.key

def account_database_path(base: Path, identity: AccountIdentity) -> Path:
    root = (base.parent / (base.stem + "_accounts")).resolve()
    folder = root / identity.key
    path = folder / "workspace.db"
    # Server configuration chooses the root; browser values never choose a path.
    if folder.is_symlink() or path.is_symlink() or path.resolve().parent != folder:
        raise ValueError("The account workspace path is invalid.")
    return path

def account_settings(settings: WebSettings, identity: AccountIdentity) -> WebSettings:
    return replace(settings, database_path=account_database_path(settings.database_path, identity))
