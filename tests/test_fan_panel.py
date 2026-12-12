import json
import unittest
from collections import Counter
from pathlib import Path

from fan_data.importer import import_csv
from fan_data.panel import build_panel

SAMPLES = Path(__file__).resolve().parents[1] / "fan_data" / "samples"


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.comments = import_csv((SAMPLES / "comments.csv").read_bytes()).messages
        self.chat = import_csv((SAMPLES / "livestream_chat.csv").read_bytes()).messages
        self.messages = self.comments + self.chat

    def test_demo_records_provenance_and_draws_from_each_profile(self):
        panel = build_panel(self.messages, seed=7)
        self.assertEqual(panel["weight_basis"], "authors")
        self.assertEqual(panel["panel_version"], 2)
        self.assertEqual(panel["sample_size"], 20)
        self.assertEqual(panel["source_counts"], {"comment": 12, "livestream_chat": 8})
        personas = panel["personas"]
        self.assertEqual(len(personas), 2000)
        self.assertEqual(len({p["persona_id"] for p in personas}), 2000)
        self.assertTrue(all(p["persona_id"].startswith("syn_") for p in personas))
        segments = {s["segment_id"]: s for s in panel["segments"]}
        self.assertEqual(len(segments), 5)
        self.assertEqual(segments["lineup"]["source_counts"], {"comment": 3, "livestream_chat": 3})
        counts = Counter(p["segment_id"] for p in personas)
        for segment in segments.values():
            observed = segment["message_count"]
            self.assertEqual(sum(segment["source_counts"].values()), observed)
            self.assertEqual(sum(p["count"] for p in segment["profile"]), observed)
            self.assertEqual(segment["weight"], observed / 20)
            self.assertEqual(segment["persona_count"], counts[segment["segment_id"]])
            self.assertEqual(segment["persona_count"], observed * 100)
        for persona in personas:
            profile = segments[persona["segment_id"]]["profile"]
            self.assertIn(persona["attributes"], [p["attributes"] for p in profile])

    def test_seed_replays_independently_of_order_and_previous_runs(self):
        first = build_panel(self.messages, seed=17)
        second = build_panel(self.messages, seed=18)
        self.assertNotEqual(
            [p["attributes"] for p in first["personas"]],
            [p["attributes"] for p in second["personas"]],
        )
        self.assertEqual(first, build_panel(reversed(self.messages), seed=17))
        for source in (self.comments, self.chat):
            self.assertEqual(len(build_panel(source, seed=17)["personas"]), 2000)

    def test_only_accepted_messages_affect_weights_and_contacts_never_become_topics(self):
        messages = import_csv(
            b"source_type,text\ncomment,@headliner price?\ncomment,bus\n"
            b"livestream_chat,hello secret@example.org\nother,band\ncomment,@contact"
        ).messages
        panel = build_panel(messages, seed=0)
        self.assertEqual(panel["source_counts"], {"comment": 2, "livestream_chat": 1})
        self.assertEqual(panel["sample_size"], 3)
        self.assertEqual([s["persona_count"] for s in panel["segments"]], [667, 667, 666])
        for segment in panel["segments"]:
            self.assertEqual(segment["weight"], 1 / 3)
        output = json.dumps(panel)
        for original in ("headliner", "secret", "@", "hello"):
            self.assertNotIn(original, output)

    def test_empty_sample_and_noninteger_seed_cannot_generate(self):
        with self.assertRaisesRegex(ValueError, "usable message"):
            build_panel([], seed=1)
        with self.assertRaisesRegex(ValueError, "integer"):
            build_panel(self.messages, seed="@private")  # type: ignore[arg-type]
