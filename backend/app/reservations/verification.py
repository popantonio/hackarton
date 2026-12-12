"""Email verification for reservations.

A reservation counts only after the fan opens the emailed link and confirms
it. Links are single-purpose random tokens; only their SHA-256 hash is stored,
so a database copy cannot be used to confirm reservations.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..db import from_db_time, to_db_time, transaction
from ..mail import Email
from . import lifecycle
from .lifecycle import Campaign
from .store import ClosedError, read_campaign


class InvalidTokenError(Exception):
    """The link is unknown or has been replaced by a newer one."""


class ExpiredTokenError(Exception):
    """The link is older than the verification window."""


@dataclass(frozen=True)
class Verified:
    slug: str
    already: bool


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(connection: sqlite3.Connection, reservation_id: str, *, now: datetime, ttl: timedelta) -> str | None:
    """Create a fresh verification token, replacing any earlier one.

    Returns None when the reservation is already verified, since there is
    nothing left to confirm.
    """
    token = secrets.token_urlsafe(32)
    with transaction(connection):
        updated = connection.execute(
            "UPDATE reservations SET token_hash = ?, token_expires_at = ? "
            "WHERE reservation_id = ? AND verified_at IS NULL",
            (_hash(token), to_db_time(now + ttl), reservation_id),
        ).rowcount
    return token if updated == 1 else None


def verify(connection: sqlite3.Connection, token: str, *, now: datetime) -> Verified:
    """Confirm the reservation behind a token.

    Runs in one write transaction that re-reads the campaign, so a confirmation
    can never land after the campaign was finalized, and setting verified_at
    only when it is still empty means repeated or concurrent confirmations
    count once.
    """
    with transaction(connection):
        row = connection.execute(
            "SELECT reservation_id, campaign_id, token_expires_at, verified_at FROM reservations WHERE token_hash = ?",
            (_hash(token),),
        ).fetchone()
        if row is None:
            raise InvalidTokenError
        campaign = read_campaign(connection, row["campaign_id"])
        if row["verified_at"] is not None:
            return Verified(slug=campaign.public_slug, already=True)
        if not lifecycle.accepts_reservations(campaign, now=now):
            raise ClosedError(campaign.id)
        if now >= from_db_time(row["token_expires_at"]):
            raise ExpiredTokenError
        connection.execute(
            "UPDATE reservations SET verified_at = ? WHERE reservation_id = ? AND verified_at IS NULL",
            (to_db_time(now), row["reservation_id"]),
        )
    return Verified(slug=campaign.public_slug, already=False)


def verification_email(*, to: str, campaign: Campaign, link: str, ttl: timedelta) -> Email:
    name = campaign.scenario.headliner or campaign.scenario.concept
    hours = int(ttl.total_seconds() // 3600)
    body = (
        f"Hi,\n\n"
        f"Someone (hopefully you) asked to reserve a spot for {name}.\n\n"
        f"Confirm your reservation here:\n{link}\n\n"
        f"Reserving is free. You will not be charged, and your reservation only counts once you confirm it. "
        f"The link works for {hours} hours and only until the campaign deadline.\n\n"
        f"If you did not ask for this, ignore this email and nothing will happen.\n"
    )
    return Email(to=to, subject=f"Confirm your free reservation for {name}", body=body, link=link)
