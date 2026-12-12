"""Backend settings, read from environment variables with local-demo defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    database: Path = BACKEND_DIR / "data" / "hackarton.db"
    # Stand-in for the signed-in organizer's workspace until the organizer
    # epic adds authentication. Only server-side code decides the workspace.
    workspace_id: str = "demo"
    # Where fans open public pages; used to build campaign and email links.
    public_url: str = "http://localhost:4200"
    # "capture" keeps emails in the local database for the dev inbox.
    email_backend: str = "capture"
    verification_ttl_hours: float = 48

    @property
    def verification_ttl(self) -> timedelta:
        return timedelta(hours=self.verification_ttl_hours)

    @classmethod
    def from_env(cls) -> Settings:
        defaults = cls()
        return cls(
            database=Path(os.environ.get("HACKARTON_DATABASE", defaults.database)),
            workspace_id=os.environ.get("HACKARTON_WORKSPACE", defaults.workspace_id),
            public_url=os.environ.get("HACKARTON_PUBLIC_URL", defaults.public_url).rstrip("/"),
            email_backend=os.environ.get("HACKARTON_EMAIL_BACKEND", defaults.email_backend),
            verification_ttl_hours=float(
                os.environ.get("HACKARTON_VERIFICATION_TTL_HOURS", defaults.verification_ttl_hours)
            ),
        )
