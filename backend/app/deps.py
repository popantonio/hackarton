"""Request dependencies shared by routers."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime, timezone

from fastapi import Depends, Request

from .db import open_database
from .mail import SCHEMA as MAIL_SCHEMA
from .mail import CaptureMailer, Mailer, SmtpMailer
from .ratelimit import SCHEMA as RATE_LIMIT_SCHEMA
from .reservations.store import SCHEMA as RESERVATIONS_SCHEMA
from .settings import Settings

Clock = Callable[[], datetime]
SCHEMA = RESERVATIONS_SCHEMA + MAIL_SCHEMA + RATE_LIMIT_SCHEMA


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_now(request: Request) -> datetime:
    """The current time from the app's clock, so tests can fix it."""
    return request.app.state.clock()


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    connection = open_database(request.app.state.settings.database, SCHEMA)
    try:
        yield connection
    finally:
        connection.close()


def get_mailer(request: Request, db: sqlite3.Connection = Depends(get_db)) -> Mailer:
    settings: Settings = request.app.state.settings
    if settings.email_backend == "smtp":
        return SmtpMailer(settings.smtp)
    return CaptureMailer(db)


def client_ip(request: Request) -> str:
    """The caller's address. Behind a reverse proxy, run uvicorn with
    --proxy-headers so this is the fan's address rather than the proxy's."""
    return request.client.host if request.client else "unknown"


def get_workspace_id(request: Request) -> str:
    """The organizer's workspace. Replace with the signed-in organizer's
    workspace once authentication exists; never read it from the client."""
    return request.app.state.settings.workspace_id
