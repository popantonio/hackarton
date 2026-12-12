"""Validate the public scenario, synthetic panel and provider response boundaries."""

import re
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from fan_data.panel import ENGAGEMENT, LANGUAGES, PRICE_SENSITIVITY, SEGMENT_FOCUSES
from fan_data.signals import INTERESTS

OBJECTIONS = ("price", "lineup", "access", "experience", "timing", "other")


def cents(value: int | float) -> int:
    if type(value) not in (int, float):
        raise ValueError("Use a numeric EUR amount.")
    amount = Decimal(str(value))
    if not amount.is_finite() or amount < 0 or amount > 10**12 or amount * 100 % 1:
        raise ValueError("Use a nonnegative EUR amount with at most two decimal places.")
    return int(amount * 100)


@dataclass(frozen=True)
class Scenario:
    price_eur: int | float
    headliner: str | None = None
    concept: str | None = None
    # The organizer's draft announcement, when the offer came from one. Untrusted text.
    announcement_text: str | None = None

    def __post_init__(self):
        for field in ("headliner", "concept", "announcement_text"):
            text = getattr(self, field)
            if text is not None:
                if not isinstance(text, str):
                    raise ValueError("Use text for the headliner, concept and announcement.")
                object.__setattr__(self, field, text.strip() or None)
        if self.announcement_text and len(self.announcement_text) > 2000:
            raise ValueError("Shorten the announcement to 2000 characters.")
        if not (self.headliner or self.concept):
            raise ValueError("Supply a headliner, event concept or both.")
        if cents(self.price_eur) == 0:
            raise ValueError("The EUR ticket price must be positive.")


@dataclass(frozen=True)
class Traits:
    """Evidence-based labels from a version 2 panel. No fan text."""
    language: str
    engagement_level: str
    mentioned_artists: tuple[str, ...]
    core_interests: tuple[str, ...]
    price_sensitivity: str
    evidence_summary: str


@dataclass(frozen=True)
class Persona:
    persona_id: str
    segment_id: str
    focus: str
    expression: str
    traits: Traits | None = None
    # An opaque per-panel author number, used only to resample real authors for ranges.
    author_ref: str | None = None


def _traits(raw) -> Traits | None:
    """Accept only known labels. Panels without traits (version 1) return None."""
    if raw is None:
        return None
    artists, interests = raw["mentioned_artists"], raw["core_interests"]
    summary = raw["evidence_summary"]
    if (raw["language"] not in LANGUAGES or raw["engagement_level"] not in ENGAGEMENT
            or raw["price_sensitivity"] not in PRICE_SENSITIVITY
            or not isinstance(artists, list) or len(artists) > 50
            or not all(isinstance(a, str) and 0 < len(a) <= 100 for a in artists)
            or not isinstance(interests, list) or not set(interests) <= set(INTERESTS)
            or not isinstance(summary, str) or len(summary) > 300):
        raise ValueError("Unexpected persona traits.")
    return Traits(raw["language"], raw["engagement_level"], tuple(artists), tuple(interests),
                  raw["price_sensitivity"], summary)


def read_panel(panel: dict) -> tuple[dict[str, int], dict[str, Persona]]:
    """Project A3 to a fixed vocabulary. No message text or upload metadata passes through."""
    counts = {}
    people = {}
    try:
        for segment in panel["segments"]:
            key, size = segment["segment_id"], segment["persona_count"]
            if key not in SEGMENT_FOCUSES or key in counts or type(size) is not int or size < 0:
                raise ValueError("Check panel segment IDs and counts.")
            counts[key] = size
        for row in panel["personas"]:
            pid, key = row["persona_id"], row["segment_id"]
            attrs = row["attributes"]
            if not re.fullmatch(r"syn_[a-f0-9]{16}_[0-9]{4}", pid) or pid in people:
                raise ValueError("Supply unique synthetic persona IDs.")
            if (key not in counts or attrs["focus"] not in SEGMENT_FOCUSES[key]
                    or attrs["expression"] not in ("question", "exclamation", "statement")):
                raise ValueError("Unexpected panel segment or persona attributes.")
            ref = row.get("author_ref")
            if ref is not None and not (isinstance(ref, str) and re.fullmatch(r"a\d{4,6}", ref)):
                raise ValueError("Unexpected author reference.")
            people[pid] = Persona(pid, key, attrs["focus"], attrs["expression"], _traits(row.get("traits")), ref)
        if (not people or type(panel["persona_count"]) is not int
                or panel["persona_count"] != len(people)
                or Counter(p.segment_id for p in people.values()) != Counter(counts)):
            raise ValueError("Panel counts must match the supplied personas.")
    except (KeyError, TypeError):
        raise ValueError("Supply a full fan_data panel including personas and segments.") from None
    return counts, people


@dataclass(frozen=True)
class Response:
    run_id: str
    persona_id: str
    segment_id: str
    support: bool
    objection: str | None
    max_wtp_eur: int | float | None

    def __post_init__(self):
        if type(self.support) is not bool:
            raise ValueError("Support must be true or false.")
        if self.objection is not None and self.objection not in OBJECTIONS:
            raise ValueError("Use a recognized objection category or null.")
        if self.max_wtp_eur is not None:
            cents(self.max_wtp_eur)
