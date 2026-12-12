import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from fan_data.panel import demo_panel
from simulation.evaluation import HOLDOUT, evaluate
from simulation.providers import ChoiceModel


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.survey = json.loads(HOLDOUT.read_bytes())
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "survey.json"
        self.provider = Mock()
        self.provider.name = "test"
        self.panel = json.loads((HOLDOUT.parent / "demo.json").read_bytes())["panel"]

    def compare(self):
        self.path.write_text(json.dumps(self.survey), encoding="utf-8")
        return evaluate(self.panel, self.provider, survey_path=self.path)

    def test_published_comparison_replays_against_model(self):
        result = evaluate(demo_panel(), ChoiceModel())
        self.assertEqual(result["rank_by"], "at_or_above_pct")
        live, stream = result["comparisons"]
        for row in (live, stream):
            self.assertEqual(row["scenario"]["price_eur"], 56)
            self.assertEqual(row["survey"]["price_count"], 93)
            self.assertEqual(row["simulated"]["price_count"], 2000)
            self.assertFalse(row["rank_disagrees"])
        self.assertAlmostEqual(live["gap_pp"], -18.85)
        self.assertAlmostEqual(stream["gap_pp"], 7.90)
        self.assertIn("Rounded", result["limitations"])

    def test_model_only_sees_offers_and_rank_disagreements_are_reported(self):
        # Same concept, two prices. One known zero, one known amount, six unknowns.
        self.survey["results"][0]["scenario"] = {"headliner": "A", "price_eur": 61}
        self.survey["results"][1]["scenario"] = {"headliner": "A", "price_eur": 60}

        def replies(run_id, scenario, batch):
            return [
                {"run_id": run_id, "persona_id": p.persona_id, "segment_id": p.segment_id,
                 "support": True, "objection": None, "max_wtp_eur": amount}
                for p, amount in zip(batch, [0, 60] + [None] * 6)
            ]

        self.provider.respond.side_effect = replies
        expensive, cheap = self.compare()["comparisons"]
        self.assertTrue(expensive["rank_disagrees"])
        self.assertTrue(cheap["rank_disagrees"])
        self.assertEqual(expensive["simulated"]["rank"], 2)
        self.assertEqual(cheap["simulated"]["rank"], 1)
        self.assertEqual(cheap["simulated"]["price_count"], 2)
        self.assertEqual(cheap["gap_pp"], 49)
        for call, row in zip(self.provider.respond.call_args_list, self.survey["results"]):
            self.assertEqual(call.args[1].headliner, "A")
            self.assertEqual(call.args[1].price_eur, row["scenario"]["price_eur"])
        self.survey["results"][0]["at_or_above_pct"] = 1
        tied = self.compare()["comparisons"]
        self.assertEqual([r["survey"]["rank"] for r in tied], [1, 1])

    def test_incomplete_or_unpriced_simulation_does_not_produce_a_ranking(self):
        for size in (0, 8):
            self.provider.respond.side_effect = lambda rid, scenario, batch: [
                {"run_id": rid, "persona_id": p.persona_id, "segment_id": p.segment_id,
                 "support": True, "objection": None, "max_wtp_eur": None}
                for p in batch[:size]
            ]
            with self.assertRaisesRegex(ValueError, "completed runs"):
                self.compare()

    def test_distinct_shares_that_round_to_the_same_percentage_are_ranked_correctly(self):
        self.panel = demo_panel()

        def replies(run_id, scenario, batch):
            amounts = ([60] + [0] * 999 if scenario.concept == "In-person concert"
                       else [60, 60] + [0] * 1997)
            return [
                {"run_id": run_id, "persona_id": p.persona_id, "segment_id": p.segment_id,
                 "support": True, "objection": None,
                 "max_wtp_eur": amounts[i] if i < len(amounts) else None}
                for i, p in enumerate(batch)
            ]

        self.provider.respond.side_effect = replies
        result = evaluate(self.panel, self.provider, batch_size=2000)
        a, b = [row["simulated"] for row in result["comparisons"]]
        self.assertEqual(a["at_or_above_pct"], b["at_or_above_pct"])
        self.assertEqual((a["rank"], b["rank"]), (2, 1))

    def test_malformed_or_duplicate_survey_offers_are_rejected_before_provider_calls(self):
        first, second = self.survey["results"]
        for invalid in ([first], [first, first], [first, second | {"price_count": 0}],
                        [first, second | {"at_or_above_pct": 101}], [first, {}]):
            self.survey["results"] = invalid
            with self.assertRaises(ValueError):
                self.compare()
        self.provider.respond.assert_not_called()
