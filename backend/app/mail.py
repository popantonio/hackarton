"""Outgoing email.

The local demo uses CaptureMailer, which stores messages in the database so a
fan can open their verification link from the dev inbox without a live email
provider. Any object with the same send() method can replace it.
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from .db import to_db_time

SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox (
    message_id TEXT PRIMARY KEY,
    to_address TEXT NOT NULL,
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    link TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS outbox_by_time ON outbox (created_at);
"""


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    body: str
    link: str | None = None


class DeliveryError(Exception):
    """The email could not be handed to the provider."""


class Mailer(Protocol):
    def send(self, email: Email, *, now: datetime) -> None: ...


class CaptureMailer:
    """Stores emails locally instead of sending them."""

    def __init__(self, connection: sqlite3.Connection):
        self._db = connection

    def send(self, email: Email, *, now: datetime) -> None:
        self._db.execute(
            "INSERT INTO outbox (message_id, to_address, subject, body, link, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), email.to, email.subject, email.body, email.link, to_db_time(now)),
        )


def captured(connection: sqlite3.Connection, *, limit: int = 50) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT * FROM outbox ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
    ).fetchall()
