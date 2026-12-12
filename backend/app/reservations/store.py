"""SQLite persistence for campaigns.

Organizer actions go through CampaignStore, which is bound to one workspace
from trusted server-side context, so a campaign ID from another workspace
behaves exactly like a missing one.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime
from decimal import Decimal

from ..db import from_db_time, to_db_time, transaction
from . import lifecycle
from .lifecycle import Campaign, Scenario, Status

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (
    campaign_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('draft', 'published', 'confirmed', 'unsuccessful')),
    scenario TEXT NOT NULL,
    target INTEGER NOT NULL CHECK (target >= 1),
    deadline TEXT NOT NULL,
    created_at TEXT NOT NULL,
    published_at TEXT,
    public_slug TEXT UNIQUE,
    finalized_at TEXT,
    verified_count INTEGER
);
CREATE INDEX IF NOT EXISTS campaigns_by_workspace ON campaigns (workspace_id, created_at);
CREATE INDEX IF NOT EXISTS campaigns_due ON campaigns (status, deadline);

-- One row per normalized email and campaign. A reservation counts toward the
-- target only once verified_at is set, and only if that is before the deadline.
-- email is the normalized form used for counting; contact_email is the address
-- as the fan typed it, used to deliver the verification email.
CREATE TABLE IF NOT EXISTS reservations (
    reservation_id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns (campaign_id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    contact_email TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    token_hash TEXT UNIQUE,
    token_expires_at TEXT,
    verified_at TEXT,
    UNIQUE (campaign_id, email)
);
"""


class NotFoundError(LookupError):
    """Missing and out-of-workspace campaigns look the same to callers."""


def _scenario_json(scenario: Scenario) -> str:
    return json.dumps({
        "run_id": scenario.run_id,
        "headliner": scenario.headliner,
        "concept": scenario.concept,
        "price_eur": str(scenario.price_eur),
    })


def _campaign(row: sqlite3.Row) -> Campaign:
    scenario = json.loads(row["scenario"])
    return Campaign(
        id=row["campaign_id"],
        workspace_id=row["workspace_id"],
        status=Status(row["status"]),
        scenario=Scenario(
            run_id=scenario["run_id"],
            headliner=scenario["headliner"],
            concept=scenario["concept"],
            price_eur=Decimal(scenario["price_eur"]),
        ),
        target=row["target"],
        deadline=from_db_time(row["deadline"]),
        created_at=from_db_time(row["created_at"]),
        published_at=from_db_time(row["published_at"]),
        public_slug=row["public_slug"],
        finalized_at=from_db_time(row["finalized_at"]),
        verified_count=row["verified_count"],
    )


def verified_count(connection: sqlite3.Connection, campaign: Campaign) -> int:
    """Verified reservations confirmed strictly before the deadline."""
    return connection.execute(
        "SELECT COUNT(*) FROM reservations WHERE campaign_id = ? AND verified_at IS NOT NULL AND verified_at < ?",
        (campaign.id, to_db_time(campaign.deadline)),
    ).fetchone()[0]


def read_campaign(connection: sqlite3.Connection, campaign_id: str) -> Campaign | None:
    row = connection.execute("SELECT * FROM campaigns WHERE campaign_id = ?", (campaign_id,)).fetchone()
    return _campaign(row) if row else None


def settle(connection: sqlite3.Connection, campaign: Campaign, *, now: datetime) -> Campaign:
    """Record the outcome of a campaign whose deadline has arrived.

    The count and the status change happen in one write transaction, and the
    update only applies to a campaign that is still published, so concurrent
    or repeated calls all return the same stored outcome.
    """
    if not lifecycle.is_due(campaign, now=now):
        return campaign
    with transaction(connection):
        current = read_campaign(connection, campaign.id)
        if not lifecycle.is_due(current, now=now):
            return current
        final = lifecycle.finalize(current, verified_count=verified_count(connection, current), now=now)
        connection.execute(
            "UPDATE campaigns SET status = ?, finalized_at = ?, verified_count = ? "
            "WHERE campaign_id = ? AND status = 'published'",
            (final.status, to_db_time(final.finalized_at), final.verified_count, final.id),
        )
    return final


def settle_due(connection: sqlite3.Connection, *, now: datetime) -> list[Campaign]:
    """Finalize every campaign whose deadline has arrived, for a scheduled job."""
    rows = connection.execute(
        "SELECT * FROM campaigns WHERE status = 'published' AND deadline <= ?", (to_db_time(now),)
    ).fetchall()
    return [settle(connection, _campaign(row), now=now) for row in rows]


def find_by_slug(connection: sqlite3.Connection, slug: str, *, now: datetime) -> Campaign | None:
    """Public lookup. Drafts have no slug, so only published campaigns are found."""
    row = connection.execute("SELECT * FROM campaigns WHERE public_slug = ?", (slug,)).fetchone()
    return settle(connection, _campaign(row), now=now) if row else None


def progress(connection: sqlite3.Connection, campaign: Campaign) -> int:
    """Verified reservations so far, or the final count once the campaign has an outcome."""
    if campaign.verified_count is not None:
        return campaign.verified_count
    return verified_count(connection, campaign)


class ClosedError(Exception):
    """The campaign is not accepting reservations."""


def request_reservation(
    connection: sqlite3.Connection, campaign_id: str, *, email: str, contact_email: str, now: datetime
) -> tuple[str, bool]:
    """Record a fan's reservation request.

    Returns the reservation ID and whether it is new. A repeated request for
    the same normalized email returns the existing reservation, so requests
    can never create a second reservation for one inbox.
    """
    with transaction(connection):
        campaign = read_campaign(connection, campaign_id)
        if campaign is None or not lifecycle.accepts_reservations(campaign, now=now):
            raise ClosedError(campaign_id)
        created = connection.execute(
            "INSERT INTO reservations (reservation_id, campaign_id, email, contact_email, requested_at) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (campaign_id, email) DO NOTHING",
            (str(uuid.uuid4()), campaign_id, email, contact_email, to_db_time(now)),
        ).rowcount == 1
        reservation_id = connection.execute(
            "SELECT reservation_id FROM reservations WHERE campaign_id = ? AND email = ?", (campaign_id, email)
        ).fetchone()[0]
    return reservation_id, created


class CampaignStore:
    """Organizer operations on the campaigns of one workspace."""

    def __init__(self, connection: sqlite3.Connection, *, workspace_id: str):
        self._db = connection
        self._workspace_id = workspace_id

    def _owned(self, campaign_id: str) -> Campaign:
        campaign = read_campaign(self._db, campaign_id)
        if campaign is None or campaign.workspace_id != self._workspace_id:
            raise NotFoundError(campaign_id)
        return campaign

    def create_draft(self, *, scenario: Scenario, target: int, deadline: datetime, now: datetime) -> Campaign:
        draft = lifecycle.new_draft(
            campaign_id=str(uuid.uuid4()),
            workspace_id=self._workspace_id,
            scenario=scenario,
            target=target,
            deadline=deadline,
            now=now,
        )
        self._db.execute(
            "INSERT INTO campaigns (campaign_id, workspace_id, status, scenario, target, deadline, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (draft.id, draft.workspace_id, draft.status, _scenario_json(draft.scenario), draft.target,
             to_db_time(draft.deadline), to_db_time(draft.created_at)),
        )
        return draft

    def get(self, campaign_id: str, *, now: datetime) -> Campaign:
        return settle(self._db, self._owned(campaign_id), now=now)

    def list(self, *, now: datetime) -> list[Campaign]:
        rows = self._db.execute(
            "SELECT * FROM campaigns WHERE workspace_id = ? ORDER BY created_at DESC, campaign_id",
            (self._workspace_id,),
        ).fetchall()
        return [settle(self._db, _campaign(row), now=now) for row in rows]

    def publish(self, campaign_id: str, *, now: datetime) -> Campaign:
        with transaction(self._db):
            campaign = self._owned(campaign_id)
            published = lifecycle.publish(campaign, now=now)
            if published is not campaign:
                self._db.execute(
                    "UPDATE campaigns SET status = ?, published_at = ?, public_slug = ? "
                    "WHERE campaign_id = ? AND status = 'draft'",
                    (published.status, to_db_time(published.published_at), published.public_slug, published.id),
                )
        return published
