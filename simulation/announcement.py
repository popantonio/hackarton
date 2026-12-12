"""Read a free-text festival announcement: named artists, prices and what kind of news it is."""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

from fan_data.profiles import load_profiles, to_eur

MAX_LENGTH = 2000
TYPES = ("full_drop", "lineup", "pricing", "concept")
_NUMBER = r"\d{1,3}(?:[.,\s]\d{3})+(?![\d])|\d+(?:[.,]\d{1,2})?"
_CURRENCY = r"€|eur(?:o|os)?\b|lei\b|ron\b"
_PRICE = re.compile(rf"(?:(?P<before>{_CURRENCY})\s*(?P<a>{_NUMBER}))|(?:(?P<b>{_NUMBER})\s*(?P<after>{_CURRENCY}))")


def fold(text: str) -> str:
    """Lowercase and drop diacritics so 'Costinești' and 'costinesti' compare equal."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _amount(raw: str) -> Decimal | None:
    raw = raw.replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
        raw = re.sub(r"[.,]", "", raw)
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None
    return value if value > 0 else None


def _artists(folded: str, profiles: list[dict]) -> list[str]:
    found = {}
    for profile in profiles:
        for artist in profile["artists"]:
            for name in (artist["name"], *artist.get("aliases", [])):
                match = re.search(rf"(?<!\w){re.escape(fold(name))}(?!\w)", folded)
                if match and artist["name"] not in found:
                    found[artist["name"]] = match.start()
    return sorted(found, key=found.get)


def _prices(folded: str, rate_profile: dict) -> list[dict]:
    prices = []
    for match in _PRICE.finditer(folded):
        amount = _amount(match["a"] or match["b"])
        unit = match["before"] or match["after"]
        if amount is None:
            continue
        currency = "RON" if unit in ("lei", "ron") else "EUR"
        prices.append({"amount": float(amount), "currency": currency,
                       "price_eur": to_eur(amount, currency, rate_profile)})
    return prices


def parse(text: str, profiles: list[dict] | None = None) -> dict:
    """Report what the announcement names. The asking price is the lowest price mentioned."""
    profiles = load_profiles() if profiles is None else profiles
    folded = fold(text)
    artists = _artists(folded, profiles)
    prices = _prices(folded, profiles[0]) if profiles else []
    kind = ("full_drop" if artists and prices else "lineup" if artists
            else "pricing" if prices else "concept")
    lowest = min((p["price_eur"] for p in prices), default=None)
    return {"artists": artists, "prices": prices, "price_eur": lowest, "type": kind}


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
