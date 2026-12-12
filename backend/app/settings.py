"""Backend settings, read from environment variables with local-demo defaults."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from .mail import SmtpConfig

BACKEND_DIR = Path(__file__).resolve().parent.parent


class SettingsError(ValueError):
    """The configuration cannot work, for example SMTP without a host."""


def _check_campaign_key(workspace: str, key: str) -> None:
    if not isinstance(workspace, str) or not workspace.strip():
        raise SettingsError("A campaign API key needs a workspace ID.")
    if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,}", key):
        raise SettingsError("Each workspace needs a campaign API key of at least 32 URL-safe characters.")


def check_campaign_keys(keys: dict[str, str]) -> None:
    if not isinstance(keys, dict):
        raise SettingsError("HACKARTON_CAMPAIGN_KEYS must be a JSON object keyed by workspace.")
    for workspace, key in keys.items():
        _check_campaign_key(workspace, key)
    if len(set(keys.values())) != len(keys):
        raise SettingsError("Each workspace needs its own campaign API key.")


@dataclass(frozen=True)
class RateLimit:
    limit: int
    window: timedelta


@dataclass(frozen=True)
class Settings:
    database: Path = BACKEND_DIR / "data" / "hackarton.db"
    # Workspace used only by the local campaign-seeding CLI.
    workspace_id: str = "demo"
    campaign_keys: dict[str, str] = field(default_factory=dict, repr=False, kw_only=True)
    # Where fans open public pages; used to build campaign and email links.
    public_url: str = "http://localhost:4200"
    # "capture" keeps emails in the local database for the dev inbox;
    # "smtp" delivers them through the SMTP provider below.
    email_backend: str = "capture"
    verification_ttl_hours: float = 48
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_security: str = "starttls"
    email_from: str = '"AI, Please!" <no-reply@ai-please.local>'
    # Reservation requests from one IP address, across campaigns.
    requests_per_ip: RateLimit = RateLimit(20, timedelta(minutes=10))
    # Verification emails to one inbox per campaign, including resends.
    emails_per_address: RateLimit = RateLimit(3, timedelta(hours=1))
    # Confirmation attempts from one IP address.
    verifications_per_ip: RateLimit = RateLimit(30, timedelta(minutes=10))

    @property
    def verification_ttl(self) -> timedelta:
        return timedelta(hours=self.verification_ttl_hours)

    @property
    def smtp(self) -> SmtpConfig:
        return SmtpConfig(
            host=self.smtp_host or "",
            port=self.smtp_port,
            username=self.smtp_username,
            password=self.smtp_password,
            sender=self.email_from,
            security=self.smtp_security,
        )

    def check(self) -> None:
        check_campaign_keys(self.campaign_keys)
        if self.email_backend not in ("capture", "smtp"):
            raise SettingsError(f"HACKARTON_EMAIL_BACKEND must be capture or smtp, not {self.email_backend!r}.")
        if self.email_backend == "smtp" and not self.smtp_host:
            raise SettingsError("HACKARTON_EMAIL_BACKEND=smtp needs HACKARTON_SMTP_HOST.")
        if self.smtp_security not in ("starttls", "ssl", "none"):
            raise SettingsError("HACKARTON_SMTP_SECURITY must be starttls, ssl or none.")

    @classmethod
    def from_env(cls) -> Settings:
        defaults = cls()
        env = os.environ.get
        return cls(
            database=Path(env("HACKARTON_DATABASE", defaults.database)),
            workspace_id=env("HACKARTON_WORKSPACE", defaults.workspace_id),
            campaign_keys=json.loads(env("HACKARTON_CAMPAIGN_KEYS", "{}")),
            public_url=env("HACKARTON_PUBLIC_URL", defaults.public_url).rstrip("/"),
            email_backend=env("HACKARTON_EMAIL_BACKEND", defaults.email_backend),
            verification_ttl_hours=float(env("HACKARTON_VERIFICATION_TTL_HOURS", defaults.verification_ttl_hours)),
            smtp_host=env("HACKARTON_SMTP_HOST", defaults.smtp_host),
            smtp_port=int(env("HACKARTON_SMTP_PORT", defaults.smtp_port)),
            smtp_username=env("HACKARTON_SMTP_USERNAME", defaults.smtp_username),
            smtp_password=env("HACKARTON_SMTP_PASSWORD", defaults.smtp_password),
            smtp_security=env("HACKARTON_SMTP_SECURITY", defaults.smtp_security),
            email_from=env("HACKARTON_EMAIL_FROM", defaults.email_from),
        )
