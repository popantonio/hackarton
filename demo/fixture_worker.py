"""Use the shared import and simulation contracts from the local organizer demo."""

import base64
import json
import os
import sys
from itertools import cycle
from pathlib import Path

from fan_data.importer import UploadError, import_csv
from fan_data.panel import build_panel
from simulation import Scenario, SimulationRun
from simulation import announcement
from simulation.demo import FixtureProvider
from simulation.providers import ChoiceModel


def diagnostics(errors, filename):
    return [dict(row, filename=filename) for row in errors[:20]]


def import_audience(files):
    messages = []
    errors = []
    skipped = 0
    for filename, data in files:
        try:
            result = import_csv(data)
        except UploadError as error:
            report = dict(error.report or {})
            report["errors"] = diagnostics(report.get("errors", []), filename)
            return {"report": dict(report, error=f"{filename}: {error}")}
        messages.extend(result.messages)
        skipped += len(result.errors)
        errors.extend(diagnostics(result.errors, filename))
    report = {"accepted": len(messages), "skipped": skipped, "errors": errors[:20]}
    try:
        panel = build_panel(messages, seed=42)
    except UploadError as error:
        return {"report": dict(report, error=str(error))}
    return {"report": report, "panel": panel}


def panel_answers(panel, examples, run_id):
    """Cycle the fixed answers within each segment, using the full set for new segments."""
    answers = {}
    for segment in panel["segments"]:
        key = segment["segment_id"]
        matching = [row for row in examples if row["segment_id"] == key]
        answers[key] = cycle(matching or examples)
    return [
        dict(next(answers[person["segment_id"]]), run_id=run_id,
             persona_id=person["persona_id"], segment_id=person["segment_id"])
        for person in panel["personas"]
    ]


def provider(panel, fixture, run_id, replay):
    """Answer with the choice model. The seeded example and HACKARTON_SIMULATION=fixture replay fixed answers."""
    if replay or os.environ.get("HACKARTON_SIMULATION") == "fixture":
        return FixtureProvider(panel_answers(panel, fixture["responses"], run_id))
    return ChoiceModel()


def simulate(request, replay=False):
    fixture = json.loads(Path("simulation/fixtures/demo.json").read_text(encoding="utf-8"))
    run_id = request["id"]
    panel = request.get("panel", fixture["panel"])
    return SimulationRun(panel, Scenario(**request["offer"]),
                         provider(panel, fixture, run_id, replay), run_id=run_id).execute()


def sample(filename):
    data = (Path("fan_data/samples") / filename).read_bytes()
    return import_audience([(filename, data)])


def seed():
    return {
        "comments": sample("comments.csv"),
        "chat": sample("livestream_chat.csv"),
        "report": simulate({"id": "open-air-comments", "offer": {
            "concept": "Open Air Sessions", "price_eur": 35,
        }}, replay=True),
    }


def announce():
    """Parse a draft announcement and build its offer, or explain what is missing."""
    request = json.load(sys.stdin)
    text = request.get("text") or ""
    result = {"understood": announcement.parse(text), "offer": None, "error": None}
    try:
        offer = announcement.offer(text, price_eur=request.get("price_eur"),
                                   headliner=request.get("headliner"), concept=request.get("concept"))
        Scenario(**offer)
        result["offer"] = offer
    except ValueError as error:
        result["error"] = str(error)
    return result


def upload():
    files = json.load(sys.stdin)
    return import_audience((file["name"], base64.b64decode(file["data"])) for file in files)


if __name__ == "__main__":
    operations = {"seed": seed, "upload": upload, "announce": announce, "scenario": lambda: simulate(json.load(sys.stdin))}
    print(json.dumps(operations[sys.argv[1]]()))
