"""Sliding-window rate limits stored in SQLite, shared by all API workers."""

from __future__ import annotations

import hashlib
import sqlite3
from datetime import datetime, timedelta

from .db import to_db_time, transaction

SCHEMA = """
CREATE TABLE IF NOT EXISTS rate_events (
    bucket TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS rate_events_by_bucket ON rate_events (bucket, at);
CREATE INDEX IF NOT EXISTS rate_events_by_time ON rate_events (at);
"""

# Events older than this are never needed by any limit.
_RETENTION = timedelta(days=1)


def bucket(kind: str, *parts: str) -> str:
    """A bucket name that never stores personal data such as emails or IPs in clear text."""
    digest = hashlib.sha256("\x1f".join(parts).encode()).hexdigest()[:32]
    return f"{kind}:{digest}"


def allow(connection: sqlite3.Connection, name: str, *, limit: int, window: timedelta, now: datetime) -> bool:
    """Record one attempt and say whether it is within the limit.

    Refused attempts are not recorded, so a client that waits regains access
    when its earlier attempts leave the window.
    """
    with transaction(connection):
        connection.execute("DELETE FROM rate_events WHERE at <= ?", (to_db_time(now - _RETENTION),))
        recent = connection.execute(
            "SELECT COUNT(*) FROM rate_events WHERE bucket = ? AND at > ?", (name, to_db_time(now - window))
        ).fetchone()[0]
        if recent >= limit:
            return False
        connection.execute("INSERT INTO rate_events (bucket, at) VALUES (?, ?)", (name, to_db_time(now)))
    return True
