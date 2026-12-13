"""Read Romanian and English fan text: topic, language, interests, prices and named artists.

Rules run on folded text: lowercase without diacritics, so 'Prețul e prea scump' and
'pretul e prea scump' match the same patterns. Nothing here stores or returns fan text.
"""

import re
import unicodedata
from collections.abc import Iterable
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


_CAP_WORD = r"[A-ZĂÂÎȘŞȚŢ][\w'’-]*"
_CAP_RUN = re.compile(rf"{_CAP_WORD}(?:[ \t]+{_CAP_WORD}){{0,3}}")
_SENTENCE_START = re.compile(r"(?:^|[.!?…:;\n]\s*|[\"“(]\s*)$")
_NOT_NAME_WORDS = frozenset(
    "i im i'm a an the we you he she they it my our your his her their this that these those what who why how "
    "when where which is are was be do does did can could will would should please just only also and or but "
    "if so yes no ok omg lol wow hey hello hi thanks thank love best great new old next last big news live "
    "lineup line-up headliner headliners festival fest stage tickets ticket vip ultra general access golden "
    "circle day days pass camping summer july june august iulie iunie august vara anul eu tu el ea noi voi "
    "ei ele si sa ca nu da la pe cu din de in un o mai cine cand unde ce cum de-ce care am ai are avem aveti "
    "sunt e este va vin vine merg mergem hai abia sper vrem vreau doar toata toti ne te ma ii iti salut "
    "buna mersi multumim gata asa bravo super top artistii artistul biletul biletele pretul eur ron lei"
    .split())


def fan_names(texts_by_author: Iterable[list[str]], exclude: Iterable[str] = (), min_authors: int = 2) -> list[str]:
    """Capitalized names that at least min_authors different authors write, most mentioned first.

    A name of one word must appear at least once mid-sentence, so capitalized sentence openers do
    not count. Common words and the excluded words (festival names, places) are trimmed off.
    """
    skip = _NOT_NAME_WORDS | {fold(word) for word in exclude}
    authors_by_name: dict[str, set[int]] = {}
    shown: dict[str, str] = {}
    mid_sentence: set[str] = set()
    inside: set[str] = set()
    for author, texts in enumerate(texts_by_author):
        for text in texts:
            for match in _CAP_RUN.finditer(text):
                words = match[0].split()
                offset = match.start()
                while words and fold(words[0]) in skip:
                    offset = text.index(words[0], offset) + len(words[0])
                    words.pop(0)
                while words and fold(words[-1]) in skip:
                    words.pop()
                if not words:
                    continue
                opens = bool(_SENTENCE_START.search(text[:text.index(words[0], offset)]))
                # A sentence may open with a verb before the name: "Bring Travis Scott".
                for candidate in (words, words[1:]) if opens and len(words) > 1 else (words,):
                    if any(fold(word) in skip for word in candidate) or len(candidate[0]) < 2:
                        continue
                    key = fold(" ".join(candidate))
                    shown.setdefault(key, " ".join(candidate))
                    authors_by_name.setdefault(key, set()).add(author)
                    if len(candidate) > 1 or not opens:
                        mid_sentence.add(key)
                    if not opens:
                        inside.add(key)
    kept = {key for key, who in authors_by_name.items() if len(who) >= min_authors and key in mid_sentence}
    # "Bring Travis Scott" opens a sentence with a verb: keep "Travis Scott". "Lil Uzi Vert" also
    # appears mid-sentence, so it stays whole and "Uzi Vert" goes.
    for longer in sorted(kept, key=len, reverse=True):
        for shorter in [k for k in kept if longer in kept and longer.endswith(" " + k)]:
            kept.discard(shorter if longer in inside else longer)
    return [shown[key] for key in sorted(kept, key=lambda key: (-len(authors_by_name[key]), key))]
