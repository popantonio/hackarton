"""Shared test helpers: a fixed clock and a temporary app database."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from app.db import open_database
from app.reservations.lifecycle import Scenario
from app.reservations.store import SCHEMA

START = datetime(2026, 12, 12, 10, 0, tzinfo=timezone.utc)
DEADLINE = START + timedelta(days=7)
CAMPAIGN_KEYS = {"demo": "a" * 32, "other": "b" * 32}


def campaign_headers(workspace="demo"):
    return {"Authorization": f"Bearer {CAMPAIGN_KEYS[workspace]}"}


class FixedClock:
    def __init__(self, now: datetime = START):
        self.now = now

    def __call__(self) -> datetime:
        return self.now


def scenario(**overrides) -> Scenario:
    values = {"run_id": "fixture-v1", "headliner": None, "concept": "After Hours", "price_eur": Decimal("48")}
    return Scenario(**(values | overrides))


class DatabaseTestCase(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(temp) / "test.db"
        self.db = self.connect()

    def connect(self):
        connection = open_database(self.database, SCHEMA)
        self.addCleanup(connection.close)
        return connection
