"""Reproducible, message-weighted sampling with a fixed vocabulary."""

import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from .importer import SOURCES, Message, import_csv, require_fresh

PANEL_SIZE = 2_000

# First matching focus wins. Never use free-form text as a label or attribute.
_FOCUSES = {
    "value": {
        "early_bird": r"\bearly[ -]bird\b",
        "discounts": r"\b(discounts?|deals?|cheaper)\b",
        "ticket_price": r"€|\b(price[sd]?|costs?|expensive|afford\w*|budget|eur)\b",
    },
    "access": {
        "accessibility": r"\b(accessib\w*|wheelchair\w*)\b",
        "transport": r"\b(bus(es)?|train|shuttle|parking|transport|travel)\b",
        "accommodation": r"\b(camp\w*|hotels?|accommodation)\b",
    },
    "lineup": {
        "headliner": r"\bheadliners?\b",
        "artists": r"\b(artists?|acts?|bands?|djs?|line[ -]?up)\b",
        "performance": r"\b(music|songs?|encore|sets?)\b",
    },
    "experience": {
        "production": r"\b(lights?|sound|visuals?|stages?)\b",
        "amenities": r"\b(food|drinks?|water|toilets?)\b",
        "atmosphere": r"\b(crowd|dance|vibes?|atmosphere)\b",
    },
}

# Public vocabulary for consumers that accept exported panels.
SEGMENT_FOCUSES = {name: frozenset(focuses) for name, focuses in _FOCUSES.items()}
SEGMENT_FOCUSES["general"] = frozenset({"event"})


@dataclass(frozen=True, order=True)
class Attributes:
    focus: str
    expression: str


def _topic(text: str) -> tuple[str, str]:
    for segment, focuses in _FOCUSES.items():
        for focus, pattern in focuses.items():
            if re.search(pattern, text, re.IGNORECASE):
                return segment, focus
    return "general", "event"


def _expression(text: str) -> str:
    if "?" in text:
        return "question"
    return "exclamation" if "!" in text else "statement"


def _source_counts(messages: list[Message]) -> dict[str, int]:
    counts = Counter(m.source_type for m in messages)
    return {source: counts[source] for source in SOURCES}


def _segment_sizes(groups: dict[str, list], total: int) -> dict[str, int]:
    """Allocate remaining places by largest fractional remainder, then name."""
    quotas = {key: divmod(len(rows) * PANEL_SIZE, total) for key, rows in groups.items()}
    sizes = {key: whole for key, (whole, _) in quotas.items()}
    ranked = sorted(quotas, key=lambda key: (-quotas[key][1], key))
    for key in ranked[:PANEL_SIZE - sum(sizes.values())]:
        sizes[key] += 1
    return sizes


def _segments(messages: list[Message]) -> list[dict]:
    groups = defaultdict(list)
    for message in messages:
        segment, focus = _topic(message.text)
        attributes = Attributes(focus, _expression(message.text))
        groups[segment].append((message, attributes))

    sizes = _segment_sizes(groups, len(messages))
    segments = []
    for name, rows in sorted(groups.items()):
        observed = Counter(attributes for _, attributes in rows)
        segments.append({
            "segment_id": name,
            "message_count": len(rows),
            "source_counts": _source_counts([m for m, _ in rows]),
            "weight": len(rows) / len(messages),
            "persona_count": sizes[name],
            "profile": [
                {"attributes": asdict(attrs), "count": count}
                for attrs, count in sorted(observed.items())
            ],
        })
    return segments


def _sample(segments: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed)
    # Give equivalent panels a stable namespace, independent of upload IDs.
    metadata = json.dumps([seed, segments], sort_keys=True).encode()
    namespace = hashlib.sha256(metadata).hexdigest()[:16]
    personas: list[dict] = []
    for segment in segments:
        profile = segment["profile"]
        draws = rng.choices(
            [entry["attributes"] for entry in profile],
            weights=[entry["count"] for entry in profile],
            k=segment["persona_count"],
        )
        for attributes in draws:
            personas.append({
                "persona_id": f"syn_{namespace}_{len(personas) + 1:04d}",
                "segment_id": segment["segment_id"],
                "attributes": attributes.copy(),
            })
    rng.shuffle(personas)
    return personas


def build_panel(messages: Iterable[Message], *, seed: int) -> dict:
    """Construct a panel from normalized messages. Pilot callers use AudienceStore."""
    sample = list(messages)
    if not sample:
        raise ValueError("Import at least one usable message before generation.")
    if type(seed) is not int:
        raise ValueError("Use an integer seed.")
    require_fresh(sample)
    segments = _segments(sample)
    return {
        "seed": seed,
        "weight_basis": "accepted_messages",
        "sample_size": len(sample),
        "source_counts": _source_counts(sample),
        "persona_count": PANEL_SIZE,
        "segments": segments,
        "personas": _sample(segments, seed),
    }


def demo_panel(seed: int = 42) -> dict:
    """Build the same bundled audience for fan_data and simulation demos."""
    samples = Path(__file__).parent / "samples"
    messages = []
    for filename in ("comments.csv", "livestream_chat.csv"):
        messages.extend(import_csv((samples / filename).read_bytes()).messages)
    return build_panel(messages, seed=seed)
