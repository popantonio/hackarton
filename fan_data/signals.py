"""Read Romanian and English fan text: topic, language, interests, prices and named artists.

Rules run on folded text: lowercase without diacritics, so 'Prețul e prea scump' and
'pretul e prea scump' match the same patterns. Nothing here stores or returns fan text.
"""

import re
import unicodedata
from decimal import Decimal, InvalidOperation

# Segment and focus vocabulary is shared with simulation; the first matching focus wins.
FOCUS_RULES = {
    "value": {
        "early_bird": r"\bearly[ -]?birds?\b|\bpre[ -]?sale\b|\bprimul val\b",
        "discounts": r"\b(discounts?|deals?|cheaper|reduceri|reducere|oferta|oferte|promo\w*|mai ieftin\w*)\b",
        "ticket_price": r"€|\b(price[sd]?|costs?|expensive|afford\w*|budget|eur|pret\w*|scump\w*|ieftin\w*|costa\w*|bani|lei|ron)\b",
    },
    "access": {
        "accessibility": r"\b(accessib\w*|wheelchair\w*|accesibil\w*|scaun cu rotile|dizabilit\w*)\b",
        "transport": r"\b(bus(es)?|train|shuttle|parking|transport\w*|travel|autobuz\w*|trenul|trenuri|tren|parcar\w*|masina|trafic)\b",
        "accommodation": r"\b(camp\w*|hotels?|accommodation|cazare\w*|cort\w*|pensiun\w*)\b",
    },
    "lineup": {
        "headliner": r"\bheadliners?\b|\bcap de afis\b",
        "artists": r"\b(artists?|acts?|bands?|djs?|line[ -]?up|artist\w*|trupa|trupe|invitat\w*)\b",
        "performance": r"\b(music|songs?|encore|sets?|muzic\w*|melodi\w*|piesa|piese|recital\w*)\b",
    },
    "experience": {
        "production": r"\b(lights?|sound|visuals?|stages?|lumini\w*|sunet\w*|scena|scene\w*|artificii)\b",
        "amenities": r"\b(food|drinks?|water|toilets?|mancare\w*|bautur\w*|apa|toalet\w*|dusuri)\b",
        "atmosphere": r"\b(crowd|dance|vibes?|atmosphere|atmosfer\w*|dans\w*|multime\w*|energi\w*)\b",
    },
}

INTERESTS = {
    "pricing": FOCUS_RULES["value"]["ticket_price"] + "|" + FOCUS_RULES["value"]["discounts"]
               + "|" + FOCUS_RULES["value"]["early_bird"],
    "vip": r"\b(vip|golden circle|backstage|meet (and|&) greet|loja)\b",
    "travel_camping": FOCUS_RULES["access"]["transport"] + "|" + FOCUS_RULES["access"]["accommodation"],
    "lineup_headliners": FOCUS_RULES["lineup"]["headliner"] + "|" + FOCUS_RULES["lineup"]["artists"],
    "sound_production": FOCUS_RULES["experience"]["production"] + r"|\b(production|productie|fireworks)\b",
    "safety_crowd": r"\b(safety|safe|security|siguranta|paza|aglomera\w*|inghesu\w*|medical|ambulanta|crowd crush)\b",
}

_PRICE_HIGH = re.compile(
    r"\b(too expensive|overpriced|rip ?off|can'?t afford|too much|prea scump\w*|scump\w*|jaf|t[z]?eapa"
    r"|nu (imi|mi) permit|nu-mi permit|exagerat\w*|prea mult\w*)\b")
_PRICE_LOW = re.compile(
    r"\b(worth it|worth every|take my money|cheap|ieftin\w*|merita|ia-mi banii|whatever it costs"
    r"|nu conteaza pretul)\b")

_RO_WORDS = frozenset(
    "si sa ca nu este sunt la pe cu din mai foarte pentru asta acest ce cand unde fost vin vine vreau "
    "avem aveti bilet bilete pret scump daca dar doar toate anul vara multumim mersi hai gen lume "
    "nimic cine ati frate tare abia astept".split())
_EN_WORDS = frozenset(
    "the and is are to of for with this that you your we they it was be have has can will not so what when "
    "where who why how please love great best next tickets ticket price too very just get got need want "
    "amazing awesome".split())
_RO_LETTERS = re.compile("[ăâîșşțţ]", re.IGNORECASE)

_NUMBER = r"\d{1,3}(?:[.,\s]\d{3})+(?!\d)|\d+(?:[.,]\d{1,2})?"
_CURRENCY = r"€|eur(?:o|os)?\b|lei\b|ron\b"
_PRICE = re.compile(rf"(?:(?P<before>{_CURRENCY})\s*(?P<a>{_NUMBER}))|(?:(?P<b>{_NUMBER})\s*(?P<after>{_CURRENCY}))")


def fold(text: str) -> str:
    """Lowercase and drop diacritics so 'Costinești' and 'costinesti' compare equal."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def topic(text: str) -> tuple[str, str]:
    """Return the first matching (segment, focus), or ('general', 'event')."""
    folded = fold(text)
    for segment, focuses in FOCUS_RULES.items():
        for focus, pattern in focuses.items():
            if re.search(pattern, folded):
                return segment, focus
    return "general", "event"


def language(text: str) -> str:
    """Classify as ro, en, mixed or unknown from common words and Romanian letters."""
    words = re.findall(r"[a-z']+", fold(text))
    ro = sum(word in _RO_WORDS for word in words) + 2 * len(_RO_LETTERS.findall(text))
    en = sum(word in _EN_WORDS for word in words)
    if not ro and not en:
        return "unknown"
    if ro and en and min(ro, en) / max(ro, en) >= 1 / 3:
        return "mixed"
    return "ro" if ro > en else "en"


def interests(text: str) -> list[str]:
    folded = fold(text)
    return [name for name, pattern in INTERESTS.items() if re.search(pattern, folded)]


def price_sentiment(text: str) -> str | None:
    """'high' when the text complains about price, 'low' when it shrugs it off, else None."""
    folded = fold(text)
    if _PRICE_HIGH.search(folded):
        return "high"
    return "low" if _PRICE_LOW.search(folded) else None


def _amount(raw: str) -> Decimal | None:
    raw = raw.replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
        raw = re.sub(r"[.,]", "", raw)
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation:
        return None
    return value if value > 0 else None


def prices(text: str, ron_per_eur: float) -> list[dict]:
    """Every amount with a currency, in order, with lei converted at the given rate."""
    found = []
    for match in _PRICE.finditer(fold(text)):
        amount = _amount(match["a"] or match["b"])
        if amount is None:
            continue
        unit = match["before"] or match["after"]
        currency = "RON" if unit in ("lei", "ron") else "EUR"
        eur = amount if currency == "EUR" else amount / Decimal(str(ron_per_eur))
        found.append({"amount": float(amount), "currency": currency,
                      "price_eur": float(eur.quantize(Decimal("0.01")))})
    return found


def artists(text: str, profiles: list[dict]) -> list[str]:
    """Profile artists named in the text, by first mention. Unknown names are never reported."""
    folded = fold(text)
    found = {}
    for profile in profiles:
        for artist in profile["artists"]:
            for name in (artist["name"], *artist.get("aliases", [])):
                match = re.search(rf"(?<!\w){re.escape(fold(name))}(?!\w)", folded)
                if match and (artist["name"] not in found or match.start() < found[artist["name"]]):
                    found[artist["name"]] = match.start()
    return sorted(found, key=found.get)
