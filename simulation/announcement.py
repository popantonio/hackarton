"""Read a free-text festival announcement: named artists, the ticket price and what kind of news it is.

The announcement is the only input. Prices can be stated outright ("Abonament 1.203 lei"), as a change to
the current price ("prices go up by 15 euros", "20% off") or left out, in which case the festival's current
published price stands.
"""

import re
from decimal import Decimal

from fan_data.profiles import load_profiles
from fan_data.signals import _NUMBER, _PRICE, _amount, artists, fold
from simulation.choice_v2 import DEFAULT_ANCHOR_EUR, anchor_price

MAX_LENGTH = 2000
TYPES = ("full_drop", "lineup", "pricing", "concept")
__all__ = ["MAX_LENGTH", "TYPES", "current_price", "fold", "offer", "parse"]

_UP_BEFORE = re.compile(
    r"(?:\bup by|\bincreas\w* (?:by|of)|\brais\w* (?:\w+ )?by|\bhigher by|\bplus|\+|\bextra"
    r"|\bcresc\w* cu|\bscump\w* cu|\bmajorare (?:de|cu)|\bmajor\w* cu|\bcu inca)\s*$")
_DOWN_BEFORE = re.compile(
    r"(?:\bdown by|\bdrop\w* by|\bfall\w* by|\breduc\w* (?:by|cu|de)|\bcut by|\blower\w* by|\bdiscount of"
    r"|\bsave|\bminus|\bscad\w* cu|\bieftin\w* cu|\breducere (?:de|cu))\s*$")
_UP_AFTER = re.compile(r"^\s*(?:more|extra|higher|in plus|mai mult|mai scump\w*)\b")
_DOWN_AFTER = re.compile(r"^\s*(?:off|less|cheaper|lower|discount|mai putin|mai ieftin\w*|reducere)\b")
_PERCENT = re.compile(rf"(?P<n>{_NUMBER})\s*%")

_WORD = r"[A-Z0-9](?:[\w'$&-]|[.!](?=\w))*"
_NAME = rf"{_WORD}(?:[ \t]+{_WORD}){{0,3}}"
_NAMES = rf"{_NAME}(?:\s*(?:,|\band\b|\bsi\b|\bși\b)\s*{_NAME})*"
_SPLIT = re.compile(r"\s*,\s*|\s+(?:and|si|și)\s+")
_NAME_THEN_VERB = re.compile(
    rf"({_NAMES})(?=\s+(?i:is coming|are coming|comes?\b|is joining|join|will headline|headlines?\b|will play"
    r"|play|will perform|perform|is back|returns|live\b|vine|vin\b|ajung|canta|va canta|concerteaza"
    r"|e confirmat|este confirmat|sunt confirmati))")
_LABEL_THEN_NAME = re.compile(rf"(?i:headliners?|headlining|featuring|feat\.|starring|cap de afis)\s*:?\s*({_NAMES})")
_NOT_NAMES = frozenset(
    "we it this that everyone tickets ticket prices price festival summer vara biletele preturile pretul "
    "abonamentul big news breaking".split())


def current_price(profiles: list[dict] | None) -> float:
    """The festival's published full-festival price: the anchor fans compare every offer with."""
    return anchor_price(profiles[0]) if profiles and len(profiles) == 1 else DEFAULT_ANCHOR_EUR


def _direction(folded: str, start: int, end: int) -> int:
    before, after = folded[max(0, start - 30):start], folded[end:end + 20]
    if _UP_BEFORE.search(before) or _UP_AFTER.search(after):
        return 1
    if _DOWN_BEFORE.search(before) or _DOWN_AFTER.search(after):
        return -1
    return 0


def _prices(text: str, ron_per_eur: float, current: float) -> list[dict]:
    """Every amount with a currency or a direction, in order, marked as a set price or a change."""
    folded = fold(text)
    found = []
    for match in _PRICE.finditer(folded):
        amount = _amount(match["a"] or match["b"])
        if amount is None:
            continue
        currency = "RON" if (match["before"] or match["after"]) in ("lei", "ron") else "EUR"
        eur = amount if currency == "EUR" else amount / Decimal(str(ron_per_eur))
        direction = _direction(folded, match.start(), match.end())
        found.append({"start": match.start(), "amount": float(amount), "currency": currency,
                      "price_eur": float(eur.quantize(Decimal("0.01"))),
                      "kind": ("increase", "set", "decrease")[1 - direction] if direction else "set"})
    for match in _PERCENT.finditer(folded):
        amount = _amount(match["n"])
        direction = _direction(folded, match.start(), match.end())
        if amount is None or not direction or amount >= 100:
            continue
        found.append({"start": match.start(), "amount": float(amount), "currency": "%",
                      "price_eur": round(current * float(amount) / 100, 2),
                      "kind": "increase" if direction > 0 else "decrease"})
    found.sort(key=lambda p: p.pop("start"))
    return found


def _unlisted(text: str, known: list[str], profiles: list[dict]) -> list[str]:
    """Names the text presents as performers that are not in the festival profile, by first mention."""
    festival = {fold(word) for p in profiles for word in re.findall(r"\w+", p["name"])}
    taken = {fold(name) for name in known}
    found = {}
    for pattern in (_NAME_THEN_VERB, _LABEL_THEN_NAME):
        for match in pattern.finditer(text):
            for part in _SPLIT.split(match[1]):
                words = part.split()
                while words and fold(words[0]) in _NOT_NAMES | festival:
                    words.pop(0)
                name = " ".join(words)
                if name and fold(name) not in taken and not set(map(fold, words)) <= festival:
                    found.setdefault(name, match.start(1) + match[1].find(name))
    return sorted(found, key=found.get)


def parse(text: str, profiles: list[dict] | None = None) -> dict:
    """Report what the announcement names and the ticket price it implies.

    A price stated outright wins (the lowest one). Otherwise the first change is applied to the current
    price, and with neither the current price stands.
    """
    profiles = load_profiles() if profiles is None else profiles
    current = current_price(profiles)
    named = artists(text, profiles)
    unlisted = _unlisted(text, named, profiles)
    found = _prices(text, profiles[0]["ron_per_eur"]["value"], current) if profiles else []
    set_prices = [p["price_eur"] for p in found if p["kind"] == "set"]
    changes = [p for p in found if p["kind"] != "set"]
    if set_prices:
        basis, change, price = "named", None, min(set_prices)
    elif changes:
        change = changes[0]["price_eur"] * (1 if changes[0]["kind"] == "increase" else -1)
        basis, price = "change", round(max(0.01, current + change), 2)
    else:
        basis, change, price = "current", None, current
    folded = fold(text)
    performers = sorted(named + unlisted, key=lambda name: folded.find(fold(name)))
    kind = ("full_drop" if performers and found else "lineup" if performers
            else "pricing" if found else "concept")
    return {"artists": named, "unlisted_artists": unlisted, "headliner": performers[0] if performers else None,
            "prices": found, "current_price_eur": current, "price_change_eur": change, "price_basis": basis,
            "price_eur": price, "type": kind}


def offer(text: str, *, price_eur=None, headliner: str | None = None, concept: str | None = None,
          profiles: list[dict] | None = None) -> dict:
    """Build a scenario offer from the announcement. Keyword fields, when given, win over the text."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Paste an announcement draft.")
    if len(text) > MAX_LENGTH:
        raise ValueError(f"Shorten the announcement to {MAX_LENGTH} characters.")
    understood = parse(text, profiles)
    headliner = (headliner or "").strip() or understood["headliner"]
    concept = (concept or "").strip() or None
    if not headliner and not concept:
        concept = " ".join(text.splitlines()[0].split())[:120]
    price = price_eur if price_eur is not None else understood["price_eur"]
    return {"headliner": headliner, "concept": concept, "price_eur": price, "announcement_text": text}
