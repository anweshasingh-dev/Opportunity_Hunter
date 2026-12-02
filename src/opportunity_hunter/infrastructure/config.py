"""Read local configuration without exposing secrets or changing process state."""

import os
from pathlib import Path
from typing import Mapping

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError


class ConfigurationError(ValueError):
    pass


class LLMSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: str = "gemini"
    model: str = Field(default="gemini-3.5-flash-lite", pattern=r"^[a-z0-9.-]{1,100}$")
    api_key: SecretStr = SecretStr("")
    max_cost_per_run: float = Field(default=0.03, gt=0, le=1, allow_inf_nan=False)
    max_output_tokens: int = Field(default=2048, ge=256, le=4096)
    max_input_bytes: int = Field(default=18000, ge=1000, le=24000)
    timeout_seconds: int = Field(default=25, ge=1, le=60)

    @property
    def key_configured(self) -> bool:
        key = self.api_key.get_secret_value().strip()
        return bool(key) and not key.lower().startswith(("paste_", "your_", "replace_"))

    @classmethod
    def from_environment(
        cls, env_file: Path | None = Path(".env"), *, environ: Mapping[str, str] | None = None
    ) -> "LLMSettings":
        try:
            local = dotenv_values(env_file, interpolate=False, encoding="utf-8-sig") if env_file else {}
            values = {**local, **(os.environ if environ is None else environ)}
            return cls(
                provider=values.get("LLM_PROVIDER") or "gemini",
                model=values.get("LLM_MODEL") or "gemini-3.5-flash-lite",
                api_key=SecretStr((values.get("LLM_API_KEY") or "").strip()),
                max_cost_per_run=float(values.get("LLM_MAX_COST_PER_RUN") or "0.03"),
            )
        except (OSError, ValueError, ValidationError):
            raise ConfigurationError(
                "Could not load model configuration. Check LLM_PROVIDER, LLM_MODEL and "
                "LLM_MAX_COST_PER_RUN in your local .env file."
            ) from None

class DiscoverySettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    api_key: SecretStr = SecretStr("")
    max_cost_usd: float = Field(default=0.03, gt=0, le=0.12, allow_inf_nan=False)

    @property
    def key_configured(self) -> bool:
        key = self.api_key.get_secret_value().strip()
        return bool(key) and not key.lower().startswith(("paste_", "your_", "replace_"))

    @classmethod
    def from_environment(
        cls, env_file: Path | None = Path(".env"), *, environ: Mapping[str, str] | None = None,
    ) -> "DiscoverySettings":
        try:
            local = dotenv_values(env_file, interpolate=False, encoding="utf-8-sig") if env_file else {}
            values = {**local, **(os.environ if environ is None else environ)}
            return cls(
                api_key=SecretStr((values.get("OLOSTEP_API_KEY") or "").strip()),
                max_cost_usd=float(values.get("DISCOVERY_MAX_COST_USD") or "0.03"),
            )
        except (OSError, ValueError, ValidationError):
            raise ConfigurationError("Check OLOSTEP_API_KEY and DISCOVERY_MAX_COST_USD in .env.") from None
