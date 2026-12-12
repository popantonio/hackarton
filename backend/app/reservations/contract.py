"""The shared campaign contract: JSON shapes used by the organizer flow and
the public reservation pages. See docs/campaign-contract.md."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, PlainSerializer, model_validator

from .lifecycle import Campaign, Scenario, Status

# Prices travel as JSON numbers (48 or 48.5) and are kept as Decimal inside.
PriceEur = Annotated[
    Decimal,
    Field(gt=0, max_digits=8, decimal_places=2),
    PlainSerializer(float, return_type=float, when_used="json"),
]


def _utc(moment: datetime) -> datetime:
    return moment.astimezone(timezone.utc)


class ScenarioSnapshot(BaseModel):
    """The approved offer, in the same shape as the simulation report's scenario."""

    model_config = ConfigDict(extra="forbid")

    headliner: str | None = Field(default=None, max_length=200)
    concept: str | None = Field(default=None, max_length=500)
    price_eur: PriceEur

    @model_validator(mode="after")
    def _needs_headliner_or_concept(self) -> ScenarioSnapshot:
        if not (self.headliner or "").strip() and not (self.concept or "").strip():
            raise ValueError("Provide a headliner, an event concept, or both.")
        return self

    def to_domain(self, run_id: str) -> Scenario:
        return Scenario(run_id=run_id, headliner=self.headliner, concept=self.concept, price_eur=self.price_eur)

    @classmethod
    def from_domain(cls, scenario: Scenario) -> ScenarioSnapshot:
        return cls(headliner=scenario.headliner, concept=scenario.concept, price_eur=scenario.price_eur)


class DraftRequest(BaseModel):
    """Organizer approval of a completed simulation run: its run_id and scenario
    come straight from the simulation report."""

    model_config = ConfigDict(extra="forbid")

    run_id: str = Field(min_length=1, max_length=200)
    scenario: ScenarioSnapshot
    target: int = Field(ge=1, le=1_000_000, description="Verified reservations needed to confirm the event.")
    deadline: AwareDatetime = Field(description="Reservations must be verified before this moment.")


class Outcome(BaseModel):
    """Set once, at the deadline, and never changed afterwards."""

    verified_count: int
    finalized_at: datetime


class CampaignView(BaseModel):
    """What the organizer sees for a campaign in their workspace."""

    id: str
    status: Status
    run_id: str = Field(description="The approved simulation run.")
    scenario: ScenarioSnapshot
    price_eur: PriceEur
    target: int
    deadline: datetime
    created_at: datetime
    published_at: datetime | None
    public_slug: str | None = Field(description="Set when published; the public page lives at /c/{public_slug}.")
    outcome: Outcome | None

    @classmethod
    def from_domain(cls, campaign: Campaign) -> CampaignView:
        outcome = None
        if campaign.finalized_at is not None:
            outcome = Outcome(verified_count=campaign.verified_count, finalized_at=_utc(campaign.finalized_at))
        return cls(
            id=campaign.id,
            status=campaign.status,
            run_id=campaign.scenario.run_id,
            scenario=ScenarioSnapshot.from_domain(campaign.scenario),
            price_eur=campaign.price_eur,
            target=campaign.target,
            deadline=_utc(campaign.deadline),
            created_at=_utc(campaign.created_at),
            published_at=_utc(campaign.published_at) if campaign.published_at else None,
            public_slug=campaign.public_slug,
            outcome=outcome,
        )


class PublicCampaignView(BaseModel):
    """What anyone with the public link sees. No internal IDs or workspace data."""

    slug: str
    status: Status = Field(description="published, confirmed or unsuccessful. Drafts are never public.")
    headliner: str | None
    concept: str | None
    price_eur: PriceEur = Field(description="Expected ticket price. Reserving is free.")
    target: int
    verified_count: int = Field(description="Verified reservations so far, or the final count after the deadline.")
    deadline: datetime
    accepting_reservations: bool

    @classmethod
    def from_domain(cls, campaign: Campaign, *, verified_count: int, accepting: bool) -> PublicCampaignView:
        return cls(
            slug=campaign.public_slug,
            status=campaign.status,
            headliner=campaign.scenario.headliner,
            concept=campaign.scenario.concept,
            price_eur=campaign.price_eur,
            target=campaign.target,
            verified_count=verified_count,
            deadline=_utc(campaign.deadline),
            accepting_reservations=accepting,
        )


class ReservationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(min_length=3, max_length=254)


class ReservationAccepted(BaseModel):
    """The same answer for new and repeated requests, so the endpoint does not
    reveal whether an address has already reserved."""

    message: str


class VerifyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: str = Field(min_length=10, max_length=200)


class VerifyResult(BaseModel):
    slug: str = Field(description="The campaign's public slug, for linking back to its page.")
    already_confirmed: bool
    message: str
