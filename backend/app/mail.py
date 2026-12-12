"""Outgoing email.

The local demo uses CaptureMailer, which stores messages in the database so a
fan can open their verification link from the dev inbox without a live email
provider. The pilot uses SmtpMailer with a real provider. Any object with the
same send() method can replace either.
"""

from __future__ import annotations

import smtplib
import sqlite3
import ssl
import uuid
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import make_msgid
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


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    username: str | None
    password: str | None
    sender: str
    security: str = "starttls"  # "starttls", "ssl" or "none" (local test servers only)
    timeout: float = 15


class SmtpMailer:
    """Sends through an SMTP provider. Raises DeliveryError if the provider refuses."""

    def __init__(self, config: SmtpConfig):
        self._config = config

    def send(self, email: Email, *, now: datetime) -> None:
        config = self._config
        message = EmailMessage()
        message["From"] = config.sender
        message["To"] = email.to
        message["Subject"] = email.subject
        message["Date"] = now
        message["Message-ID"] = make_msgid(domain=config.sender.rsplit("@", 1)[-1].strip(">"))
        message.set_content(email.body)
        try:
            if config.security == "ssl":
                client = smtplib.SMTP_SSL(config.host, config.port, timeout=config.timeout,
                                          context=ssl.create_default_context())
            else:
                client = smtplib.SMTP(config.host, config.port, timeout=config.timeout)
            with client:
                if config.security == "starttls":
                    client.starttls(context=ssl.create_default_context())
                if config.username:
                    client.login(config.username, config.password or "")
                client.send_message(message)
        except (OSError, smtplib.SMTPException) as error:
            raise DeliveryError(f"{type(error).__name__}: {error}") from error


def captured(connection: sqlite3.Connection, *, limit: int = 50) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT * FROM outbox ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,)
    ).fetchall()
