"""Describe how each kind of fan reacted, with templated sentences backed by that group's numbers.

Groups combine segment, engagement level and language from the persona traits. No fan text is
quoted or paraphrased: every sentence is built from labels and counts.
"""

from collections import Counter, defaultdict
from statistics import median

from .contracts import read_panel

MIN_SHARE = 0.05
MAX_GROUPS = 6
_ENGAGEMENT = {"casual": "One-time commenters", "repeat": "Repeat commenters", "superfan": "Superfans"}
_LANGUAGE = {"ro": "writing in Romanian", "en": "writing in English", "mixed": "mixing Romanian and English"}
_OBJECTION = {"price": "the price", "lineup": "the lineup", "access": "travel or access",
              "experience": "the on-site experience", "timing": "the timing", "other": "other reasons"}


def _label(segment: str, engagement: str | None, language: str | None) -> str:
    who = _ENGAGEMENT.get(engagement, "Fans")
    lang = _LANGUAGE.get(language)
    return f"{who}{' ' + lang if lang else ''} in the {segment} segment"


def _eur(value: float) -> str:
    return "€" + f"{value:,.2f}".rstrip("0").rstrip(".")


def describe(panel: dict, responses: list[dict]) -> list[dict]:
    """Return up to six groups holding at least 5% of responses, largest first."""
    _, people = read_panel(panel)
    groups = defaultdict(list)
    artists = defaultdict(Counter)
    for row in responses:
        person = people.get(row["persona_id"])
        if person is None:
            continue
        traits = person.traits
        key = (person.segment_id, traits.engagement_level if traits else None, traits.language if traits else None)
        groups[key].append(row)
        if traits:
            artists[key].update(traits.mentioned_artists)
    total = sum(len(rows) for rows in groups.values())
    described = []
    for key, rows in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        if len(rows) < MIN_SHARE * total or len(described) == MAX_GROUPS:
            continue
        favorable = 100 * sum(r["support"] for r in rows) / len(rows)
        prices = [r["max_wtp_eur"] for r in rows if r["max_wtp_eur"] is not None]
        objections = Counter(r["objection"] for r in rows if r["objection"])
        top_objection = objections.most_common(1)[0] if objections else None
        named = [name for name, _ in artists[key].most_common(2)]
        share = 100 * len(rows) / total
        sentence = f"{_label(*key)} ({share:.0f}% of the panel): {favorable:.0f}% favorable"
        if prices:
            sentence += f", median willingness to pay {_eur(round(median(prices), 2))}"
        sentence += "."
        if top_objection:
            declined = len(rows) - sum(r["support"] for r in rows)
            sentence += (f" Of those who declined, {100 * top_objection[1] / declined:.0f}% cited "
                         f"{_OBJECTION[top_objection[0]]}.")
        if named:
            sentence += f" They mention {' and '.join(named)}."
        described.append({
            "segment_id": key[0], "engagement_level": key[1], "language": key[2],
            "persona_count": len(rows), "share_pct": round(share, 1), "favorable_pct": round(favorable, 1),
            "median_wtp_eur": round(median(prices), 2) if prices else None,
            "top_objection": top_objection[0] if top_objection else None,
            "mentioned_artists": named, "text": sentence,
        })
    return described
