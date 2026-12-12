import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fan_data.store import AudienceStore

ROOT = Path(__file__).resolve().parents[1]


class SimulationCommandTests(unittest.TestCase):
    def command(self, *args, data=None, error=False):
        run = subprocess.run(
            [sys.executable, "-m", "simulation", *args],
            cwd=ROOT, input=data, text=True, capture_output=True, timeout=30,
            env={**os.environ, "HACKARTON_API_KEY": ""},
        )
        self.assertEqual(run.returncode, 1 if error else 0, run.stderr)
        self.assertEqual(run.stdout if error else run.stderr, "")
        return json.loads(run.stderr if error else run.stdout)

    def test_demo_replays_and_optional_details_are_run_scoped(self):
        report = self.command("demo", "--details")
        rows = report.pop("responses")
        self.assertEqual(report.pop("failures"), {})
        self.assertEqual(report, self.command("demo"))
        self.assertEqual(len(rows), 8)
        self.assertEqual({row["run_id"] for row in rows}, {report["run_id"]})

    def test_permitted_panel_as_file_and_standard_input(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with AudienceStore(tmp / "test.db", workspace_id="w", organizer_id="o") as store:
            uid = store.upload(b"source_type,text\ncomment,train @fan\n")["upload_id"]
            store.grant_permission(uid)
            saved = store.generate([uid], seed=2)
        path = tmp / "panel.json"
        path.write_text(json.dumps(saved), encoding="utf-8-sig")
        args = ["run", "--price-eur", "29.50", "--headliner", "Night Tram", "--panel"]
        report = self.command(*args, path)
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["scenario"]["price_eur"], 29.5)
        self.assertEqual(report["overall"]["support_count"], 2000)
        self.assertEqual([s["segment_id"] for s in report["segments"]], ["access"])
        self.assertNotIn(saved["panel_id"], json.dumps(report))
        self.assertNotIn("@fan", json.dumps(report))
        piped = self.command(*args, "-", data=json.dumps(saved["panel"]))
        self.assertEqual(piped["overall"], report["overall"])

    def test_cli_validates_inputs_and_no_chat_fallback(self):
        args = ["run", "--price-eur", "20"]
        self.assertIn("headliner", self.command(*args, error=True)["error"])
        for extra in (["--batch-size", "0"], ["--retries", "-1"], ["--provider", "chat"]):
            self.assertIn("error", self.command(*args, "--concept", "Show", *extra, error=True))
        for data in ("secret", "[]", '{"panel": {"text":"secret"}}'):
            error = self.command(*args, "--concept", "Show", "--panel", "-", data=data, error=True)
            self.assertNotIn("secret", json.dumps(error))

    def test_evaluate_runs_the_held_out_comparison(self):
        result = self.command("evaluate")
        self.assertEqual(result["provider"], "choice-v1")
        self.assertEqual(len(result["comparisons"]), 2)
        self.assertNotIn("responses", result)
