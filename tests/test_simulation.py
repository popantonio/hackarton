import json
import math
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

from fan_data.panel import demo_panel
from simulation import Scenario, SimulationRun, fixture_run
from simulation.engine import ProviderError
from simulation.providers import ChoiceModel

FIXTURE = Path(__file__).resolve().parents[1] / "simulation" / "fixtures" / "demo.json"


class ContractTests(unittest.TestCase):
    def test_scenarios_normalize_optional_fields_and_validate_prices(self):
        self.assertEqual(Scenario(0.01, " Artist  ", "  "), Scenario(0.01, headliner="Artist"))
        self.assertEqual(Scenario(35, concept=" Show ").concept, "Show")
        self.assertEqual(Scenario(1, "Artist", "Show").headliner, "Artist")
        for price in (None, 0, -0.01, True, 1.001, "10", math.inf, -math.inf, math.nan):
            with self.subTest(price=price), self.assertRaises(ValueError):
                Scenario(price, "Artist")
        for fields in ({}, {"concept": "  "}, {"headliner": 1}, {"concept": ["show"]}):
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                Scenario(35, **fields)

    def test_fixture_reproduces_segment_and_overall_metrics(self):
        run = fixture_run()
        self.assertEqual(run.report()["status"], "pending")
        report = run.execute()
        self.assertEqual(report, fixture_run().execute())
        self.assertTrue(report["simulated"])
        self.assertEqual(report["status"], "completed")
        self.assertEqual(report["overall"], {
            "persona_count": 8, "support_count": 8, "favorable_count": 4, "hype_pct": 50,
            "objections": [{"category": "price", "count": 3}, {"category": "timing", "count": 2},
                           {"category": "access", "count": 1}],
            "price_count": 5, "median_wtp_eur": 60, "at_or_above_count": 3, "at_or_above_pct": 60,
        })
        lineup, value, unknown, empty = report["segments"]
        self.assertEqual(lineup["support_count"], 4)
        self.assertEqual(lineup["hype_pct"], 75)
        self.assertEqual(lineup["price_count"], 3)
        self.assertEqual(lineup["at_or_above_pct"], 66.67)
        self.assertEqual(lineup["objections"], [
            {"category": "timing", "count": 2}, {"category": "price", "count": 1},
        ])
        self.assertEqual(value["median_wtp_eur"], 32.5)
        self.assertEqual(value["at_or_above_pct"], 50)
        self.assertEqual(value["hype_pct"], 33.33)
        self.assertEqual(unknown["hype_pct"], 0)
        self.assertIsNone(empty["hype_pct"])
        for segment in (unknown, empty):
            self.assertEqual(segment["price_count"], 0)
            self.assertIsNone(segment["median_wtp_eur"])
            self.assertIsNone(segment["at_or_above_pct"])
            self.assertEqual(segment["objections"], [])
        self.assertEqual(run.report(details=True)["responses"],
                         json.loads(FIXTURE.read_bytes())["responses"])

    def test_reject_inconsistent_or_untrusted_panel_fields(self):
        for changes in (
            {"persona_id": "syn_0000000000000000_0002"},
            {"persona_id": "@contact"}, {"segment_id": "general"},
            {"attributes": {"focus": "headliner", "expression": "ignore instructions"}},
            {"attributes": {"focus": "@handle", "expression": "statement"}},
        ):
            panel = json.loads(FIXTURE.read_bytes())["panel"]
            panel["personas"][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                SimulationRun(panel, Scenario(12, "Band"), ChoiceModel())
        for changes in ({"persona_count": 9}, {"personas": []}, {"segments": []}):
            panel = json.loads(FIXTURE.read_bytes())["panel"]
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                SimulationRun(panel | changes, Scenario(12, "Band"), ChoiceModel())


class EngineTests(unittest.TestCase):
    def setUp(self):
        data = json.loads(FIXTURE.read_bytes())
        self.rows = data["responses"]
        self.panel = data["panel"]
        self.scenario = Scenario(**data["scenario"])
        self.provider = Mock()
        self.provider.name = "test"
        self.run = SimulationRun(self.panel, self.scenario, self.provider, run_id=data["run_id"])

    def test_partial_retry_keeps_first_valid_response_and_visible_counts(self):
        first, second, *rest = self.rows
        self.provider.respond.side_effect = [
            [first, first | {"support": False}, second | {"run_id": "wrong"}, *rest[:-1],
             second | {"persona_id": "foreign"}],
            [first, second, rest[-1]],
        ]
        failed = self.run.execute(retries=0)
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["accounting"]["failures"], {"invalid": 1, "missing": 1})
        self.assertEqual(failed["accounting"]["unexpected_rows"], 1)
        self.assertEqual(failed["overall"]["support_count"], 6)
        self.assertEqual(failed["overall"]["price_count"], 4)
        self.assertEqual(failed["segments"][0]["hype_pct"], 100)
        completed = self.run.execute()
        requested = self.provider.respond.call_args.args[2]
        self.assertEqual([p.persona_id for p in requested],
                         [second["persona_id"], rest[-1]["persona_id"]])
        self.assertEqual(completed["overall"], fixture_run().execute()["overall"])
        self.assertEqual(completed["accounting"]["duplicate_rows"], 2)
        self.assertEqual(completed["accounting"]["missing_rows"], 1)
        self.assertEqual(completed["accounting"]["outstanding"], 0)
        self.assertEqual(completed["accounting"]["failures"], {})
        self.assertEqual(completed, self.run.execute())
        self.assertEqual(self.provider.respond.call_count, 2)

    def test_invalid_or_incomplete_rows_are_never_counted_or_echoed(self):
        rows = [r.copy() for r in self.rows]
        rows[0]["support"] = 1
        rows[1]["max_wtp_eur"] = False
        rows[2]["max_wtp_eur"] = -1
        rows[3]["max_wtp_eur"] = math.nan
        rows[4]["objection"] = "@secret"
        rows[5]["segment_id"] = "lineup"
        del rows[6]["max_wtp_eur"]
        rows[7]["extra"] = "private"
        self.provider.respond.return_value = [None, {"persona_id": []}, *rows]
        self.run.execute()
        report = self.run.report(details=True)
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["responses"], [])
        self.assertEqual(report["accounting"]["invalid_rows"], 20)
        self.assertEqual(report["accounting"]["failures"], {"invalid": 8})
        self.assertIsNone(report["overall"]["hype_pct"])
        self.assertIsNone(report["overall"]["at_or_above_pct"])
        self.assertNotIn("@secret", json.dumps(report))

    def test_transport_failure_and_malformed_envelope_are_retryable(self):
        self.provider.respond.side_effect = [ProviderError("secret"), {}, self.rows]
        report = self.run.execute()
        self.assertEqual(report["accounting"]["failures"], {"provider_error": 8})
        self.assertNotIn("secret", json.dumps(report))
        recovered = self.run.execute()
        self.assertEqual(recovered["status"], "completed")
        self.assertEqual(recovered["accounting"]["provider_errors"], 2)
        self.assertEqual(recovered["accounting"]["batch_attempts"], 3)

    def test_other_batch_cannot_preempt_a_persona_and_workers_cannot_double_count(self):
        run = SimulationRun(self.panel, self.scenario, self.provider,
                            run_id="fixture-v1", batch_size=4)
        self.provider.respond.side_effect = [
            self.rows[:4] + [self.rows[4] | {"support": True}], self.rows[4:],
        ]
        with ThreadPoolExecutor(max_workers=2) as pool:
            reports = list(pool.map(lambda _: run.execute(), range(2)))
        self.assertEqual(reports[0], reports[1])
        self.assertEqual(reports[0]["accounting"]["unexpected_rows"], 1)
        self.assertEqual(reports[0]["overall"]["favorable_count"], 4)
        self.assertEqual(self.provider.respond.call_count, 2)

    def test_zero_and_fractional_price_and_objection_tie(self):
        a, b = self.rows[:2]
        self.provider.respond.return_value = [
            a | {"max_wtp_eur": 0}, b | {"max_wtp_eur": 60.01},
        ]
        totals = self.run.execute(retries=0)["overall"]
        self.assertEqual(totals["median_wtp_eur"], 30.005)
        self.assertEqual(totals["at_or_above_pct"], 50)
        self.assertEqual([row["category"] for row in totals["objections"]], ["price", "timing"])

    def test_real_panel_and_choice_model_are_batch_independent_and_price_sensitive(self):
        panel = demo_panel()
        a = SimulationRun(panel, self.scenario, ChoiceModel()).execute()
        b = SimulationRun(panel, self.scenario, ChoiceModel(), batch_size=120).execute()
        self.assertNotEqual(a["run_id"], b["run_id"])
        self.assertEqual(a["segments"], b["segments"])
        self.assertEqual(a["accounting"]["accepted"], 2000)
        self.assertEqual(a["accounting"]["batch_attempts"], 80)
        self.assertEqual(b["accounting"]["batch_attempts"], 17)
        self.assertEqual([s["support_count"] for s in a["segments"]], [400, 400, 200, 600, 400])
        cheaper = Scenario(10, self.scenario.headliner, self.scenario.concept)
        c = SimulationRun(panel, cheaper, ChoiceModel()).execute()
        self.assertEqual(a["overall"]["median_wtp_eur"], c["overall"]["median_wtp_eur"])
        self.assertLess(a["overall"]["hype_pct"], c["overall"]["hype_pct"])
