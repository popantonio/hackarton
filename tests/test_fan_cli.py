import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class CommandTests(unittest.TestCase):
    def command(self, *args, error=False):
        run = subprocess.run(
            [sys.executable, "-m", "fan_data", *args],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=30,
        )
        self.assertEqual(run.returncode, 1 if error else 0, run.stderr)
        self.assertEqual(run.stdout if error else run.stderr, "")
        return json.loads(run.stderr if error else run.stdout)

    def test_cli_replays_the_demo_and_can_omit_personas(self):
        first = self.command("demo")["panel"]
        second = self.command("demo", "--seed", "42")["panel"]
        self.assertEqual(first, second)
        self.assertEqual(len(first.pop("personas")), 2000)
        self.assertEqual(self.command("demo", "--summary")["panel"], first)

    def test_full_pilot_workflow_across_processes(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        context = ["--database", tmp / "pilot.db", "--workspace", "alpha", "--organizer", "one"]
        bad = tmp / "unusable.csv"
        bad.write_bytes(b"source_type,text\ncomment,@private\n")
        failure = self.command(*context, "upload", bad, error=True)
        self.assertEqual(failure["skipped"], 1)
        self.assertNotIn("private", json.dumps(failure))
        samples = ROOT / "fan_data" / "samples"
        ids = [
            self.command(*context, "upload", samples / name)["upload_id"]
            for name in ("comments.csv", "livestream_chat.csv")
        ]
        self.command(*context, "grant", ids[0])
        denied = self.command(*context, "generate", *ids, error=True)
        self.assertIn("permission", denied["error"])
        self.command(*context, "grant", ids[1])
        generated = self.command(*context, "generate", *ids, "--summary")
        panel = self.command(*context, "panel", generated["panel_id"])["panel"]
        self.assertEqual(panel, self.command("demo")["panel"])
        receipt = self.command(*context, "delete", ids[0])
        self.assertEqual(receipt["deleted_personas"], 2000)
        self.assertIn("not found", self.command(*context, "show", ids[0], error=True)["error"])
        missing = self.command(*context, "panel", generated["panel_id"], error=True)
        self.assertIn("not found", missing["error"])
        self.assertEqual(self.command(*context, "show", ids[1])["accepted"], 8)
