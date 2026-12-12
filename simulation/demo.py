"""Reproduce the fixed organizer example through the normal simulation engine."""

import json
from pathlib import Path

from .contracts import Scenario
from .engine import SimulationRun


class FixtureProvider:
    name = "fixture"

    def __init__(self, rows: list[dict]):
        self.rows = rows

    def respond(self, run_id, scenario, batch):
        ids = {person.persona_id for person in batch}
        return [row for row in self.rows if row["persona_id"] in ids]


def fixture_run() -> SimulationRun:
    path = Path(__file__).parent / "fixtures" / "demo.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return SimulationRun(
        data["panel"], Scenario(**data["scenario"]), FixtureProvider(data["responses"]),
        run_id=data["run_id"],
    )
