"""Campaign lifecycle rules shared by the organizer flow and public reservations.

A campaign moves one way only:

    draft --publish--> published --deadline--> confirmed | unsuccessful

These functions are pure: they take the current time as an argument and return
a new Campaign, so the rules can be tested with a fixed clock and reused by the
store, the API and background jobs.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum


class Status(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    CONFIRMED = "confirmed"
    UNSUCCESSFUL = "unsuccessful"


TERMINAL = frozenset({Status.CONFIRMED, Status.UNSUCCESSFUL})


class LifecycleError(ValueError):
    """An action is not allowed in the campaign's current state."""


@dataclass(frozen=True)
class Scenario:
    """The approved scenario, copied into the draft so later edits cannot change it.

    run_id names the completed simulation run the organizer approved.
    """

    run_id: str
    headliner: str | None
    concept: str | None
    price_eur: Decimal


@dataclass(frozen=True)
class Campaign:
    id: str
    workspace_id: str
    status: Status
    scenario: Scenario
    target: int
    deadline: datetime
    created_at: datetime
    published_at: datetime | None = None
    public_slug: str | None = None
    finalized_at: datetime | None = None
    verified_count: int | None = None

    @property
    def price_eur(self) -> Decimal:
        return self.scenario.price_eur


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise LifecycleError("Times must include a timezone, for example 2026-07-04T18:00:00Z.")
    return moment.astimezone(timezone.utc)


def validate_scenario(scenario: Scenario) -> None:
    if not scenario.run_id.strip():
        raise LifecycleError("The draft needs the run_id of the approved simulation run.")
    if not (scenario.headliner or "").strip() and not (scenario.concept or "").strip():
        raise LifecycleError("The approved scenario needs a headliner, an event concept, or both.")
    if scenario.price_eur <= 0:
        raise LifecycleError("The ticket price must be a positive amount in EUR.")
    if scenario.price_eur != scenario.price_eur.quantize(Decimal("0.01")):
        raise LifecycleError("The ticket price can have at most two decimal places.")


def new_draft(
    *, campaign_id: str, workspace_id: str, scenario: Scenario, target: int, deadline: datetime, now: datetime
) -> Campaign:
    """Snapshot an approved scenario, its EUR price, the target and the deadline."""
    validate_scenario(scenario)
    if isinstance(target, bool) or not isinstance(target, int) or target < 1:
        raise LifecycleError("The reservation target must be a whole number of at least 1.")
    deadline, now = _utc(deadline), _utc(now)
    if deadline <= now:
        raise LifecycleError("The deadline must be in the future.")
    return Campaign(
        id=campaign_id,
        workspace_id=workspace_id,
        status=Status.DRAFT,
        scenario=scenario,
        target=target,
        deadline=deadline,
        created_at=now,
    )


def publish(campaign: Campaign, *, now: datetime, slug: str | None = None) -> Campaign:
    """Make a draft public. Publishing an already published campaign changes nothing."""
    now = _utc(now)
    if campaign.status is Status.PUBLISHED:
        return campaign
    if campaign.status in TERMINAL:
        raise LifecycleError(f"This campaign is already {campaign.status} and cannot be published again.")
    if now >= campaign.deadline:
        raise LifecycleError("The deadline has passed. Create a new draft with a later deadline.")
    return replace(
        campaign,
        status=Status.PUBLISHED,
        published_at=now,
        public_slug=slug or secrets.token_urlsafe(9),
    )


def accepts_reservations(campaign: Campaign, *, now: datetime) -> bool:
    """Only explicitly published campaigns accept reservations, and only before the deadline."""
    return campaign.status is Status.PUBLISHED and _utc(now) < campaign.deadline


def is_due(campaign: Campaign, *, now: datetime) -> bool:
    """A published campaign whose deadline has arrived and still needs an outcome."""
    return campaign.status is Status.PUBLISHED and _utc(now) >= campaign.deadline


def finalize(campaign: Campaign, *, verified_count: int, now: datetime) -> Campaign:
    """Decide the outcome at the deadline.

    Confirmed if the verified count meets the target, unsuccessful otherwise.
    A campaign that already has an outcome is returned unchanged, so retries
    and concurrent finalizers always agree.
    """
    if campaign.status in TERMINAL:
        return campaign
    if campaign.status is not Status.PUBLISHED:
        raise LifecycleError("Only published campaigns have an outcome.")
    now = _utc(now)
    if now < campaign.deadline:
        raise LifecycleError("The deadline has not been reached yet.")
    if verified_count < 0:
        raise LifecycleError("The verified count cannot be negative.")
    return replace(
        campaign,
        status=Status.CONFIRMED if verified_count >= campaign.target else Status.UNSUCCESSFUL,
        finalized_at=now,
        verified_count=verified_count,
    )
