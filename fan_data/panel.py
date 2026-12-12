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
from .signals import FOCUS_RULES, artists, fan_names, fold, interests, language, price_sentiment, topic

PANEL_SIZE = 2_000
PANEL_VERSION = 2
LANGUAGES = ("ro", "en", "mixed", "unknown")
ENGAGEMENT = ("casual", "repeat", "superfan")
PRICE_SENSITIVITY = ("low", "medium", "high", "unknown")
_SEGMENT_ORDER = (*FOCUS_RULES, "general")
_LANGUAGE_NAMES = {"ro": "writes in Romanian", "en": "writes in English", "mixed": "mixes Romanian and English"}

# First matching focus wins. Never use free-form text as a label or attribute.
# Romanian and English rules live in signals.FOCUS_RULES.
_FOCUSES = FOCUS_RULES

# Public vocabulary for consumers that accept exported panels.
SEGMENT_FOCUSES = {name: frozenset(focuses) for name, focuses in _FOCUSES.items()}
SEGMENT_FOCUSES["general"] = frozenset({"event"})


@dataclass(frozen=True, order=True)
class Attributes:
    focus: str
    expression: str


def _topic(text: str) -> tuple[str, str]:
    return topic(text)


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


def _engagement(count: int) -> str:
    return "casual" if count == 1 else "repeat" if count <= 4 else "superfan"


def _price_sensitivity(texts: list[str]) -> str:
    moods = {price_sentiment(text) for text in texts}
    if "high" in moods:
        return "high"
    if "low" in moods:
        return "low"
    return "medium" if any("pricing" in interests(text) for text in texts) else "unknown"


def _summary(traits: dict) -> str:
    parts = [f"{traits['engagement_level'].capitalize()} fan"]
    if traits["language"] in _LANGUAGE_NAMES:
        parts.append(_LANGUAGE_NAMES[traits["language"]])
    if traits["core_interests"]:
        parts.append("interested in " + ", ".join(i.replace("_", " ") for i in traits["core_interests"][:3]))
    if traits["mentioned_artists"]:
        parts.append("mentions " + ", ".join(traits["mentioned_artists"][:3]))
    if traits["price_sensitivity"] in ("low", "high"):
        parts.append(f"{traits['price_sensitivity']} price sensitivity")
    return " · ".join(parts)


def _author_topic(text: str, profiles: list[dict]) -> tuple[str, str]:
    """A message naming a festival artist is about the lineup even without lineup keywords."""
    segment, focus = _topic(text)
    if segment == "general" and profiles and artists(text, profiles):
        return "lineup", "artists"
    return segment, focus


def _author(messages: list[Message], profiles: list[dict]) -> dict:
    """Summarize one author from their own messages only. No text leaves this function."""
    topics = [_author_topic(m.text, profiles) for m in messages]
    votes = Counter(segment for segment, _ in topics)
    segment = max(_SEGMENT_ORDER, key=lambda name: (votes[name], -_SEGMENT_ORDER.index(name)))
    observed = Counter(
        Attributes(focus, _expression(m.text))
        for m, (seg, focus) in zip(messages, topics) if seg == segment
    )
    texts = [m.text for m in messages]
    joined = "\n".join(texts)
    named = artists(joined, profiles) if profiles else []
    traits = {
        "language": language(joined),
        "engagement_level": _engagement(len(messages)),
        "mentioned_artists": named,
        "core_interests": sorted({i for text in texts for i in interests(text)}),
        "price_sensitivity": _price_sensitivity(texts),
    }
    traits["evidence_summary"] = _summary(traits)
    return {"segment": segment, "attributes": max(sorted(observed), key=observed.get),
            "messages": messages, "traits": traits}


def _with_fan_names(groups: list[list[Message]], profiles: list[dict]) -> list[dict]:
    """The profiles plus artists fans name that the profiles lack, so those count as favorites too."""
    from .profiles import load_profiles
    exclude = [word for p in load_profiles() for word in re.findall(r"\w+", f"{p['name']} {p['location']}")]
    known = {fold(name) for name in artists("\n".join(m.text for g in groups for m in g), profiles)}
    extra = [name for name in fan_names(([m.text for m in g] for g in groups), exclude) if fold(name) not in known]
    if not extra:
        return profiles
    return [*profiles, {"name": "Named by fans", "artists": [{"name": name} for name in extra]}]


def _authors(messages: list[Message], profiles: list[dict]) -> list[dict]:
    """Group messages by author hash. Messages without one each count as their own author."""
    groups: dict[object, list[Message]] = {}
    for index, message in enumerate(messages):
        groups.setdefault(message.author_hash or index, []).append(message)
    profiles = _with_fan_names(list(groups.values()), profiles)
    authors = [_author(group, profiles) for group in groups.values()]
    # Number authors in a content order, so refs do not depend on input order or hashes.
    authors.sort(key=lambda a: json.dumps([a["segment"], asdict(a["attributes"]), a["traits"],
                                           len(a["messages"])], sort_keys=True))
    for number, author in enumerate(authors, 1):
        author["ref"] = f"a{number:04d}"
    return authors


def _segments(authors: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for author in authors:
        groups[author["segment"]].append(author)

    sizes = _segment_sizes(groups, len(authors))
    segments = []
    for name, rows in sorted(groups.items()):
        observed = Counter(author["attributes"] for author in rows)
        messages = [m for author in rows for m in author["messages"]]
        segments.append({
            "segment_id": name,
            "author_count": len(rows),
            "message_count": len(messages),
            "source_counts": _source_counts(messages),
            "weight": len(rows) / len(authors),
            "persona_count": sizes[name],
            "profile": [
                {"attributes": asdict(attrs), "count": count}
                for attrs, count in sorted(observed.items())
            ],
        })
    return segments


def _sample(segments: list[dict], authors: list[dict], seed: int) -> list[dict]:
    rng = random.Random(seed)
    # A separate stream picks which real author backs each persona, so attribute draws stay stable.
    picker = random.Random(f"authors:{seed}")
    backing = defaultdict(list)
    for author in authors:
        backing[(author["segment"], author["attributes"])].append((author["traits"], author["ref"]))
    for candidates in backing.values():
        candidates.sort(key=lambda item: (json.dumps(item[0], sort_keys=True), item[1]))
    # Give equivalent panels a stable namespace, independent of upload IDs.
    # author_count is left out so panels without author hashes keep their version 1 IDs.
    stable = [{k: v for k, v in segment.items() if k != "author_count"} for segment in segments]
    metadata = json.dumps([seed, stable], sort_keys=True).encode()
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
            key = (segment["segment_id"], Attributes(**attributes))
            traits, ref = picker.choice(backing[key])
            personas.append({
                "persona_id": f"syn_{namespace}_{len(personas) + 1:04d}",
                "segment_id": segment["segment_id"],
                "attributes": attributes.copy(),
                "author_ref": ref,
                "traits": {**traits, "mentioned_artists": list(traits["mentioned_artists"]),
                           "core_interests": list(traits["core_interests"])},
            })
    rng.shuffle(personas)
    return personas


def build_panel(messages: Iterable[Message], *, seed: int, profiles: list[dict] | None = None) -> dict:
    """Construct a panel with one evidence-based author per persona draw.

    Messages sharing an author_hash form one author. Artists are matched against the given
    festival profiles, or all bundled profiles. Pilot callers use AudienceStore.
    """
    sample = list(messages)
    if not sample:
        raise ValueError("Import at least one usable message before generation.")
    if type(seed) is not int:
        raise ValueError("Use an integer seed.")
    require_fresh(sample)
    if profiles is None:
        from .profiles import load_profiles
        profiles = load_profiles()
    authors = _authors(sample, profiles)
    segments = _segments(authors)
    return {
        "panel_version": PANEL_VERSION,
        "seed": seed,
        "weight_basis": "authors",
        "sample_size": len(sample),
        "author_count": len(authors),
        "source_counts": _source_counts(sample),
        "persona_count": PANEL_SIZE,
        "segments": segments,
        "personas": _sample(segments, authors, seed),
    }


def demo_panel(seed: int = 42) -> dict:
    """Build the same bundled audience for fan_data and simulation demos."""
    samples = Path(__file__).parent / "samples"
    messages = []
    for filename in ("comments.csv", "livestream_chat.csv"):
        messages.extend(import_csv((samples / filename).read_bytes()).messages)
    return build_panel(messages, seed=seed)
