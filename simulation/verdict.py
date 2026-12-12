"""Turn a completed run into a GO, REVISE or NO-GO verdict with ranges from resampling real authors.

The score and thresholds are assumptions for discussion, not a forecast of ticket sales. Ranges
come from resampling the real authors behind the panel, so they show how much the result depends
on which fans happened to comment. They do not include model error.
"""

import random

from .contracts import read_panel

GO_SCORE = 65
GO_LOWER_BOUND = 50
NO_GO_BELOW = 40
WEIGHTS = {"support": 0.4, "at_price": 0.4, "core_support": 0.2}
FEW_AUTHORS = 30
RESAMPLES = 500
CORE = ("repeat", "superfan")


def _cluster(rows: list[tuple[bool, float | None, bool]], price: float) -> tuple[int, ...]:
    """Counts for one author: responses, favorable, priced, at or above price, core, core favorable."""
    priced = [wtp for _, wtp, _ in rows if wtp is not None]
    core = [support for support, _, is_core in rows if is_core]
    return (len(rows), sum(s for s, _, _ in rows), len(priced), sum(w >= price for w in priced),
            len(core), sum(core))


def _components(totals) -> dict[str, float | None]:
    n, favorable, priced, at_price, core, core_favorable = totals
    return {
        "support": 100 * favorable / n if n else None,
        "at_price": 100 * at_price / priced if priced else None,
        "core_support": 100 * core_favorable / core if core else None,
    }


def _score(components: dict) -> float | None:
    present = {k: w for k, w in WEIGHTS.items() if components[k] is not None}
    if not present:
        return None
    return sum(components[k] * w for k, w in present.items()) / sum(present.values())


def _percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, round(share * (len(ordered) - 1))))]


def _range(values: list[float]) -> list[float] | None:
    return [round(_percentile(values, 0.025), 1), round(_percentile(values, 0.975), 1)] if values else None


def decide(score: float, lower: float) -> str:
    if score >= GO_SCORE and lower >= GO_LOWER_BOUND:
        return "GO"
    return "NO-GO" if score < NO_GO_BELOW else "REVISE"


def _clusters(people: dict, responses: list[dict]) -> dict[str, list]:
    clusters: dict[str, list] = {}
    for row in responses:
        person = people.get(row["persona_id"])
        if person is None:
            continue
        key = person.author_ref or person.persona_id
        is_core = bool(person.traits and person.traits.engagement_level in CORE)
        clusters.setdefault(key, []).append((row["support"], row["max_wtp_eur"], is_core))
    return clusters


def quick_score(panel: dict, responses: list[dict], price_eur: float) -> tuple[float | None, dict]:
    """The score and its parts without ranges, for comparing many runs on one panel."""
    _, people = read_panel(panel)
    counts = [_cluster(rows, price_eur) for rows in _clusters(people, responses).values()]
    if not counts:
        return None, {key: None for key in WEIGHTS}
    point = _components(tuple(map(sum, zip(*counts))))
    return _score(point), point


def assess(panel: dict, responses: list[dict], price_eur: float, *, seed: int = 0) -> dict | None:
    """Score a run's validated responses. Returns None when no response counts."""
    _, people = read_panel(panel)
    clusters = _clusters(people, responses)
    if not clusters:
        return None
    counts = [_cluster(rows, price_eur) for _, rows in sorted(clusters.items())]
    point = _components(tuple(map(sum, zip(*counts))))
    score = _score(point)
    rng = random.Random(seed)
    samples = {key: [] for key in (*WEIGHTS, "score")}
    for _ in range(RESAMPLES):
        drawn = rng.choices(counts, k=len(counts))
        replicate = _components(tuple(map(sum, zip(*drawn))))
        for key, value in replicate.items():
            if value is not None:
                samples[key].append(value)
        value = _score(replicate)
        if value is not None:
            samples["score"].append(value)
    score_range = _range(samples["score"])
    authors = len(clusters)
    referenced = any(p.author_ref for p in people.values())
    warning = None
    if not referenced:
        warning = "This panel has no author references, so the range treats every persona as a separate fan and is too narrow."
    elif authors < FEW_AUTHORS:
        warning = f"Only {authors} real authors back this panel. Treat the verdict as a rough signal and collect more comments."
    return {
        "verdict": decide(score, score_range[0]),
        "score": round(score, 1),
        "range": score_range,
        "components": {key: {"value": None if point[key] is None else round(point[key], 1),
                             "range": _range(samples[key]), "weight": WEIGHTS[key]} for key in WEIGHTS},
        "author_count": authors,
        "warning": warning,
        "thresholds": {"go_score": GO_SCORE, "go_lower_bound": GO_LOWER_BOUND, "no_go_below": NO_GO_BELOW},
        "method": f"95% range from {RESAMPLES} resamples of the real authors behind the panel. Model error is not included.",
    }
