"""Compare matched offers on the price question asked of both samples."""

import json
from dataclasses import asdict
from pathlib import Path

from .contracts import Scenario
from .engine import Provider, SimulationRun

HOLDOUT = Path(__file__).parent / "fixtures" / "holdout.json"


def _read_survey(survey: dict) -> dict[Scenario, dict]:
    offers = {}
    try:
        for field in ("source", "limitations"):
            if not isinstance(survey[field], str) or not survey[field].strip():
                raise ValueError("Document the survey source and limitations.")
        if survey.get("url") is not None and not isinstance(survey["url"], str):
            raise ValueError("Use a text URL for the survey source.")
        for row in survey["results"]:
            scenario = Scenario(**row["scenario"])
            size, share = row["price_count"], row["at_or_above_pct"]
            if type(size) is not int or size < 1:
                raise ValueError("Supply the positive survey price sample size for each offer.")
            if type(share) not in (int, float) or not 0 <= share <= 100:
                raise ValueError("Supply the surveyed percentage at or above the price.")
            if scenario in offers:
                raise ValueError("Duplicate survey scenario.")
            offers[scenario] = {"price_count": size, "at_or_above_pct": share}
    except (KeyError, TypeError):
        raise ValueError("Check survey fields against the holdout JSON format.") from None
    if len(offers) < 2:
        raise ValueError("Ranking needs at least two distinct survey scenarios.")
    return offers


def _rank(samples: dict[Scenario, dict]) -> None:
    ranks = {}
    ordered = sorted(samples.values(), key=lambda row: row["at_or_above_pct"], reverse=True)
    for position, row in enumerate(ordered, start=1):
        row["rank"] = ranks.setdefault(row["at_or_above_pct"], position)


def evaluate(panel: dict, provider: Provider, *, survey_path: Path = HOLDOUT,
             batch_size: int = 25, retries: int = 1) -> dict:
    survey = json.loads(survey_path.read_text(encoding="utf-8-sig"))
    observed = _read_survey(survey)
    simulated = {}
    # Only the offer goes to the simulator. The same panel is used for every offer.
    for scenario in observed:
        run = SimulationRun(panel, scenario, provider, batch_size=batch_size)
        report = run.execute(retries=retries)
        totals = report["overall"]
        if report["status"] != "completed" or not totals["price_count"]:
            raise ValueError("Evaluation requires completed runs with known price responses.")
        simulated[scenario] = {
            "run_id": report["run_id"],
            "persona_count": totals["persona_count"],
            "price_count": totals["price_count"],
            "at_or_above_count": totals["at_or_above_count"],
            # Rank on the underlying shares before rounding for display.
            "at_or_above_pct": 100 * totals["at_or_above_count"] / totals["price_count"],
        }
    _rank(observed)
    _rank(simulated)
    comparisons = []
    for scenario, actual in observed.items():
        estimate = simulated[scenario]
        comparisons.append({
            "scenario": asdict(scenario), "survey": actual,
            "simulated": {**estimate, "at_or_above_pct": round(estimate["at_or_above_pct"], 2)},
            "rank_disagrees": estimate["rank"] != actual["rank"],
            "gap_pp": round(estimate["at_or_above_pct"] - actual["at_or_above_pct"], 2),
        })
    return {
        "source": survey["source"], "url": survey.get("url"),
        "limitations": survey["limitations"], "provider": provider.name,
        "rank_by": "at_or_above_pct", "comparisons": comparisons,
    }
