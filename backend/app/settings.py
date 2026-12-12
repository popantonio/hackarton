"""Backend settings, read from environment variables with local-demo defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass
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

    @classmethod
    def from_env(cls) -> Settings:
        defaults = cls()
        return cls(
            database=Path(os.environ.get("HACKARTON_DATABASE", defaults.database)),
            workspace_id=os.environ.get("HACKARTON_WORKSPACE", defaults.workspace_id),
            public_url=os.environ.get("HACKARTON_PUBLIC_URL", defaults.public_url).rstrip("/"),
        )
