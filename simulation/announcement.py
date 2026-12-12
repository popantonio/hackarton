"""Read a free-text festival announcement: named artists, prices and what kind of news it is."""

from fan_data.profiles import load_profiles
from fan_data.signals import artists, fold, prices

MAX_LENGTH = 2000
TYPES = ("full_drop", "lineup", "pricing", "concept")
__all__ = ["MAX_LENGTH", "TYPES", "fold", "offer", "parse"]


def parse(text: str, profiles: list[dict] | None = None) -> dict:
    """Report what the announcement names. The asking price is the lowest price mentioned."""
    profiles = load_profiles() if profiles is None else profiles
    named = artists(text, profiles)
    found = prices(text, profiles[0]["ron_per_eur"]["value"]) if profiles else []
    kind = ("full_drop" if named and found else "lineup" if named
            else "pricing" if found else "concept")
    lowest = min((p["price_eur"] for p in found), default=None)
    return {"artists": named, "prices": found, "price_eur": lowest, "type": kind}


def offer(text: str, *, price_eur=None, headliner: str | None = None, concept: str | None = None,
          profiles: list[dict] | None = None) -> dict:
    """Build a scenario offer. Fields the organizer typed win over what the text names."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Paste an announcement draft.")
    if len(text) > MAX_LENGTH:
        raise ValueError(f"Shorten the announcement to {MAX_LENGTH} characters.")
    understood = parse(text, profiles)
    headliner = (headliner or "").strip() or (understood["artists"][0] if understood["artists"] else None)
    concept = (concept or "").strip() or None
    if not headliner and not concept:
        concept = " ".join(text.splitlines()[0].split())[:120]
    price = price_eur if price_eur is not None else understood["price_eur"]
    if price is None:
        raise ValueError("Add a ticket price, either in the announcement or in the price field.")
    return {"headliner": headliner, "concept": concept, "price_eur": price, "announcement_text": text}
