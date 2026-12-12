"""Public campaign endpoints, reachable by anyone with a published campaign's link."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import get_db, get_now
from . import lifecycle, store
from .contract import PublicCampaignView, ReservationAccepted, ReservationRequest
from .emails import InvalidEmailError, normalize_email
from .lifecycle import Campaign

router = APIRouter(prefix="/api/public/campaigns", tags=["public"])

Db = Annotated[sqlite3.Connection, Depends(get_db)]
Now = Annotated[datetime, Depends(get_now)]

REQUEST_RECEIVED = (
    "Thanks! Check your inbox for a link to confirm your reservation. "
    "It only counts once you confirm, and it never costs anything."
)


def _published(db: sqlite3.Connection, slug: str, now: datetime) -> Campaign:
    campaign = store.find_by_slug(db, slug, now=now)
    if campaign is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Campaign not found.")
    return campaign


@router.get("/{slug}", response_model=PublicCampaignView)
def get_public_campaign(slug: str, db: Db, now: Now) -> PublicCampaignView:
    campaign = _published(db, slug, now)
    return PublicCampaignView.from_domain(
        campaign,
        verified_count=store.progress(db, campaign),
        accepting=lifecycle.accepts_reservations(campaign, now=now),
    )


@router.post("/{slug}/reservations", status_code=status.HTTP_202_ACCEPTED, response_model=ReservationAccepted)
def request_reservation(slug: str, request: ReservationRequest, db: Db, now: Now) -> ReservationAccepted:
    """Ask to reserve a spot. Nothing is charged, and it counts only after email verification."""
    campaign = _published(db, slug, now)
    try:
        email = normalize_email(request.email)
    except InvalidEmailError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    try:
        store.request_reservation(db, campaign.id, email=email, contact_email=request.email.strip(), now=now)
    except store.ClosedError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "This campaign is no longer accepting reservations.") from error
    return ReservationAccepted(message=REQUEST_RECEIVED)
