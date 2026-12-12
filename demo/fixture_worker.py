"""Use the shared import and simulation contracts from the local organizer demo."""

import json
import sys
from pathlib import Path

from fan_data.importer import UploadError, import_csv
from simulation import Scenario, SimulationRun
from simulation.demo import FixtureProvider


def upload_report(data):
    try:
        report = import_csv(data).report
    except UploadError as error:
        if error.report is None:
            return {"error": str(error)}
        report = error.report
        report["error"] = str(error)
    # Keep the totals while bounding the number of row diagnostics on the page.
    report["errors"] = report["errors"][:20]
    return report


def simulate(request):
    fixture = json.loads(Path("simulation/fixtures/demo.json").read_text(encoding="utf-8"))
    run_id = request["id"]
    responses = [dict(row, run_id=run_id) for row in fixture["responses"]]
    run = SimulationRun(fixture["panel"], Scenario(**request["offer"]),
                        FixtureProvider(responses), run_id=run_id)
    return run.execute()


def seed():
    samples = Path("fan_data/samples")
    return {
        "comments": upload_report((samples / "comments.csv").read_bytes()),
        "chat": upload_report((samples / "livestream_chat.csv").read_bytes()),
        "report": simulate({"id": "open-air-comments", "offer": {
            "concept": "Open Air Sessions", "price_eur": 35,
        }}),
    }


if __name__ == "__main__":
    operations = {
        "seed": seed,
        "upload": lambda: upload_report(sys.stdin.buffer.read()),
        "scenario": lambda: simulate(json.load(sys.stdin)),
    }
    print(json.dumps(operations[sys.argv[1]]()))
