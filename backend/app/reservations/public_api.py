"""Public campaign endpoints, reachable by anyone with a published campaign's link."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import get_db, get_mailer, get_now, get_settings
from ..mail import Mailer
from ..settings import Settings
from . import lifecycle, store, verification
from .contract import (
    PublicCampaignView,
    ReservationAccepted,
    ReservationRequest,
    VerifyRequest,
    VerifyResult,
)
from .emails import InvalidEmailError, normalize_email
from .lifecycle import Campaign

router = APIRouter(prefix="/api/public", tags=["public"])

Db = Annotated[sqlite3.Connection, Depends(get_db)]
Now = Annotated[datetime, Depends(get_now)]
AppSettings = Annotated[Settings, Depends(get_settings)]
AppMailer = Annotated[Mailer, Depends(get_mailer)]

REQUEST_RECEIVED = (
    "Thanks! Check your inbox for a link to confirm your reservation. "
    "It only counts once you confirm, and it never costs anything."
)
CLOSED = "This campaign is no longer accepting reservations."


def _published(db: sqlite3.Connection, slug: str, now: datetime) -> Campaign:
    campaign = store.find_by_slug(db, slug, now=now)
    if campaign is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Campaign not found.")
    return campaign


@router.get("/campaigns/{slug}", response_model=PublicCampaignView)
def get_public_campaign(slug: str, db: Db, now: Now) -> PublicCampaignView:
    campaign = _published(db, slug, now)
    return PublicCampaignView.from_domain(
        campaign,
        verified_count=store.progress(db, campaign),
        accepting=lifecycle.accepts_reservations(campaign, now=now),
    )


@router.post(
    "/campaigns/{slug}/reservations", status_code=status.HTTP_202_ACCEPTED, response_model=ReservationAccepted
)
def request_reservation(
    slug: str, request: ReservationRequest, db: Db, now: Now, settings: AppSettings, mailer: AppMailer
) -> ReservationAccepted:
    """Ask to reserve a spot. Nothing is charged, and it counts only after email verification."""
    campaign = _published(db, slug, now)
    try:
        email = normalize_email(request.email)
    except InvalidEmailError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    contact_email = request.email.strip()
    try:
        reservation_id, _ = store.request_reservation(
            db, campaign.id, email=email, contact_email=contact_email, now=now
        )
    except store.ClosedError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, CLOSED) from error

    token = verification.issue_token(db, reservation_id, now=now, ttl=settings.verification_ttl)
    if token is not None:
        link = f"{settings.public_url}/verify?token={quote(token)}"
        mailer.send(
            verification.verification_email(
                to=contact_email, campaign=campaign, link=link, ttl=settings.verification_ttl
            ),
            now=now,
        )
    return ReservationAccepted(message=REQUEST_RECEIVED)


@router.post("/reservations/verify", response_model=VerifyResult)
def verify_reservation(request: VerifyRequest, db: Db, now: Now) -> VerifyResult:
    """Confirm a reservation from the emailed link. Confirming twice is harmless."""
    try:
        result = verification.verify(db, request.token, now=now)
    except verification.InvalidTokenError as error:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "This confirmation link is not valid. Use the newest email we sent you, or reserve again.",
        ) from error
    except verification.ExpiredTokenError as error:
        raise HTTPException(
            status.HTTP_410_GONE,
            "This confirmation link has expired. Reserve again on the campaign page to get a new one.",
        ) from error
    except store.ClosedError as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The campaign closed before this reservation was confirmed, so it does not count.",
        ) from error
    return VerifyResult(
        slug=result.slug,
        already_confirmed=result.already,
        message="Your reservation was already confirmed." if result.already else "Your reservation is confirmed!",
    )
