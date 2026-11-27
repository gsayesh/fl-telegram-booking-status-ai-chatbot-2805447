"""Settings.

Secrets and URLs come from environment variables (or a `.env` file that is never committed).
Wording, intents and the booking-API field mapping live in YAML files under ./config.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Telegram
    bot_token: SecretStr
    telegram_api_base_url: str | None = None  # only for a self-hosted Bot API server or the offline E2E emulator

    # Booking system API
    booking_api_base_url: str = "http://mock-api:8080"
    booking_api_key: SecretStr = SecretStr("")
    booking_api_auth_header: str = "Authorization"
    booking_api_auth_scheme: str = "Bearer"
    booking_api_timeout: float = Field(2.5, gt=0, le=10)  # hard budget per lookup, retries included
    booking_api_retries: int = Field(1, ge=0, le=3)  # retries on connection errors / 5xx only

    # Behaviour
    reference_pattern: str = r"[A-Z]{2,4}-?\d{4,8}"
    reference_example: str = "BK-12345"
    cache_ttl_seconds: int = Field(30, ge=0)
    rate_limit_per_minute: int = Field(20, ge=1)
    support_url: str | None = None
    default_language: str = "en"
    timezone: str = "America/Toronto"
    config_dir: Path = Path("config")
    log_level: str = "INFO"

    # Optional AI fallback for free-text messages (off by default)
    llm_fallback: bool = False
    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-opus-5-5"
    llm_timeout: float = Field(2.0, gt=0, le=10)

    @field_validator("bot_token")
    @classmethod
    def _token_shape(cls, value: SecretStr) -> SecretStr:
        if not re.fullmatch(r"\d{3,}:[\w-]{5,}", value.get_secret_value().strip()):
            raise ValueError("BOT_TOKEN does not look like a token from @BotFather (expected 123456789:AA...)")
        return SecretStr(value.get_secret_value().strip())

    @field_validator("reference_pattern")
    @classmethod
    def _valid_regex(cls, value: str) -> str:
        re.compile(value)
        return value

    @field_validator("support_url")
    @classmethod
    def _empty_is_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None

    def describe(self) -> str:
        """One log line with the effective config - secrets are never printed."""
        key = "set" if self.booking_api_key.get_secret_value() else "not set"
        return (f"booking API {self.booking_api_base_url} (key {key}) · timeout {self.booking_api_timeout:g}s"
                f" · retries {self.booking_api_retries} · cache {self.cache_ttl_seconds}s"
                f" · AI fallback {'on' if self.llm_fallback else 'off'}")


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a YAML mapping")
    return data
