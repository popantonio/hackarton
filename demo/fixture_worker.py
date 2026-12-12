"""Use the shared import and simulation contracts from the local organizer demo."""

import base64
import json
import os
import sys
from itertools import cycle
from pathlib import Path

from fan_data.importer import UploadError, import_csv
from fan_data.panel import build_panel
from fan_data.profiles import load_profile, load_profiles
from simulation import Scenario, SimulationRun
from simulation import announcement
from simulation.demo import FixtureProvider
from simulation.providers import ChoiceModelV2
from simulation.levers import explore
from simulation.reactions import describe
from simulation.verdict import assess


def diagnostics(errors, filename):
    return [dict(row, filename=filename) for row in errors[:20]]


def festival(profile_id):
    """The chosen festival profile, or None to use every bundled profile."""
    return load_profile(profile_id) if profile_id else None


def import_audience(files, profile_id=None):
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
    profile = festival(profile_id)
    try:
        panel = build_panel(messages, seed=42, profiles=[profile] if profile else None)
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


def provider(panel, fixture, run_id, replay, profile=None):
    """Answer with choice-v2. The seeded example and HACKARTON_SIMULATION=fixture replay fixed answers."""
    if replay or os.environ.get("HACKARTON_SIMULATION") == "fixture":
        return FixtureProvider(panel_answers(panel, fixture["responses"], run_id))
    return ChoiceModelV2(profile)


def simulate(request, replay=False):
    fixture = json.loads(Path("simulation/fixtures/demo.json").read_text(encoding="utf-8"))
    run_id = request["id"]
    panel = request.get("panel", fixture["panel"])
    profile = festival(request.get("profile"))
    scenario = Scenario(**request["offer"])
    model = provider(panel, fixture, run_id, replay, profile)
    run = SimulationRun(panel, scenario, model, run_id=run_id)
    result = run.execute()
    # Fixed answers ignore the offer, so only model runs get a verdict.
    if result["status"] == "completed" and model.name != "fixture":
        responses = run.report(details=True)["responses"]
        result["verdict"] = assess(panel, responses, scenario.price_eur)
        result["reactions"] = describe(panel, responses)
        artists = [artist["name"] for artist in profile["artists"]] if profile else []
        result["levers"] = explore(panel, scenario, model, artists)
    return result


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
    profile = festival(request.get("profile"))
    profiles = [profile] if profile else None
    result = {"understood": announcement.parse(text, profiles), "offer": None, "error": None}
    try:
        offer = announcement.offer(text, price_eur=request.get("price_eur"), profiles=profiles,
                                   headliner=request.get("headliner"), concept=request.get("concept"))
        Scenario(**offer)
        result["offer"] = offer
    except ValueError as error:
        result["error"] = str(error)
    return result


def upload():
    request = json.load(sys.stdin)
    files = request["files"] if isinstance(request, dict) else request
    profile_id = request.get("profile") if isinstance(request, dict) else None
    return import_audience(((file["name"], base64.b64decode(file["data"])) for file in files), profile_id)


def profiles():
    return [{"id": p["id"], "name": p["name"], "location": p["location"], "dates": p["dates"]}
            for p in load_profiles()]


if __name__ == "__main__":
    operations = {"seed": seed, "upload": upload, "announce": announce, "profiles": profiles, "scenario": lambda: simulate(json.load(sys.stdin))}
    print(json.dumps(operations[sys.argv[1]]()))
