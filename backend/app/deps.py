"""Request dependencies shared by routers."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from datetime import datetime, timezone

from fastapi import Request

from .db import open_database
from .reservations.store import SCHEMA as RESERVATIONS_SCHEMA
from .settings import Settings

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_now(request: Request) -> datetime:
    """The current time from the app's clock, so tests can fix it."""
    return request.app.state.clock()


def get_db(request: Request) -> Iterator[sqlite3.Connection]:
    connection = open_database(request.app.state.settings.database, RESERVATIONS_SCHEMA)
    try:
        yield connection
    finally:
        connection.close()


def get_workspace_id(request: Request) -> str:
    """The organizer's workspace. Replace with the signed-in organizer's
    workspace once authentication exists; never read it from the client."""
    return request.app.state.settings.workspace_id
