"""Re-run a scenario on the same panel at other prices and with other headliners.

Every probe uses the same panel and model, so persona draws stay paired and differences come
from the change being tested. Effects are simulated, not forecasts.
"""

from dataclasses import replace

from .contracts import Scenario, read_panel
from .engine import SimulationRun
from .verdict import quick_score

SWEEP = (0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4)
KEEP_SCORE_WITHIN = 2.0
TOP = 3


def _probe(panel: dict, scenario: Scenario, model) -> dict:
    run = SimulationRun(panel, scenario, model, run_id="probe")
    result = run.execute()
    score, parts = quick_score(panel, run.report(details=True)["responses"], scenario.price_eur)
    overall = result["overall"]
    return {"price_eur": scenario.price_eur, "score": None if score is None else round(score, 1),
            "support_pct": overall["hype_pct"], "at_price_pct": overall["at_or_above_pct"],
            "median_wtp_eur": overall["median_wtp_eur"], "core_support_pct":
            None if parts["core_support"] is None else round(parts["core_support"], 1)}


def _eur(value: float) -> str:
    return "€" + f"{value:,.2f}".rstrip("0").rstrip(".")


def mentioned(panel: dict) -> set[str]:
    """Artists at least one real author behind the panel named."""
    _, people = read_panel(panel)
    return {a for p in people.values() if p.traits for a in p.traits.mentioned_artists}


def _price(value: float) -> float:
    return max(0.01, round(value, 2))


def _change(before: float | None, after: float | None) -> str:
    return "unavailable" if before is None or after is None else f"{before} → {after}"


def explore(panel: dict, scenario: Scenario, model, artists: list[str] = ()) -> dict:
    """Return a price sweep and up to three levers ranked by score gain."""
    base = _probe(panel, scenario, model)
    sweep = []
    for factor in SWEEP:
        row = base if factor == 1.0 else _probe(panel, replace(scenario, price_eur=_price(scenario.price_eur * factor)), model)
        sweep.append({**row, "factor": factor, "current": factor == 1.0})

    levers = []
    for row in sweep:
        if row["score"] is None or base["score"] is None or row["current"]:
            continue
        gain = round(row["score"] - base["score"], 1)
        if row["factor"] < 1 and row["factor"] >= 0.8 and gain > 0:
            levers.append({"kind": "lower_price", "gain": gain, "price_eur": row["price_eur"], "text":
                           f"Lower the price from {_eur(base['price_eur'])} to {_eur(row['price_eur'])}: score "
                           f"{_change(base['score'], row['score'])} ({gain:+}), favorable support "
                           f"{_change(base['support_pct'], row['support_pct'])}%."})
        if row["factor"] > 1 and gain >= -KEEP_SCORE_WITHIN:
            levers.append({"kind": "raise_price", "gain": gain, "price_eur": row["price_eur"], "text":
                           f"Raise the price from {_eur(base['price_eur'])} to {_eur(row['price_eur'])}: the score stays "
                           f"within {KEEP_SCORE_WITHIN:g} points ({gain:+}), with {row['at_price_pct']}% still "
                           f"willing to pay."})

    # Only artists fans named: other swaps would rank random taste noise.
    named = mentioned(panel)
    for artist in artists:
        if artist == scenario.headliner or artist not in named:
            continue
        probe = _probe(panel, replace(scenario, headliner=artist), model)
        if probe["score"] is None or base["score"] is None:
            continue
        gain = round(probe["score"] - base["score"], 1)
        if gain > 0:
            levers.append({"kind": "headliner", "gain": gain, "artist": artist, "text":
                           f"Headline {artist}: score {_change(base['score'], probe['score'])} ({gain:+}), "
                           f"favorable support {_change(base['support_pct'], probe['support_pct'])}%."})

    raises = [lever for lever in levers if lever["kind"] == "raise_price"]
    best_raise = max(raises, key=lambda lever: lever["price_eur"], default=None)
    ranked = sorted((lever for lever in levers if lever["kind"] != "raise_price"),
                    key=lambda lever: lever["gain"], reverse=True)
    # Keep one slot for the highest price that holds the score, since it is a revenue lever.
    top = ranked[:TOP - 1] + [best_raise] if best_raise else ranked[:TOP]
    return {"sweep": sweep, "levers": top,
            "note": "Each lever re-runs the same panel and model with one change. Effects are simulated, not forecasts."}
