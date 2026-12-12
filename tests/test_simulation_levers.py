import os
import unittest
from unittest import mock

from demo.fixture_worker import simulate
from fan_data.importer import Message
from fan_data.panel import build_panel
from fan_data.profiles import load_profile
from simulation import Scenario
from simulation.levers import SWEEP, explore, mentioned
from simulation.providers import ChoiceModelV2

BEACH = load_profile("beach-please-2026")
TEXTS = ["Vreau Tyla!", "Tyla la mare te rog", "Future e cel mai tare", "Prea scump", "Unde e cazarea?", "Ne vedem acolo"]
PANEL = build_panel([Message("comment", t, None, f"{i:064x}") for i, t in enumerate(TEXTS * 5)], seed=1, profiles=[BEACH])
ARTISTS = [a["name"] for a in BEACH["artists"]]


def run(price, headliner="Future"):
    return explore(PANEL, Scenario(price, headliner=headliner, concept="Beach weekend"), ChoiceModelV2(BEACH), ARTISTS)


class LeverTests(unittest.TestCase):
    def test_the_sweep_covers_sixty_to_one_forty_percent_and_support_falls_with_price(self):
        sweep = run(150)["sweep"]
        self.assertEqual([row["factor"] for row in sweep], list(SWEEP))
        self.assertEqual([row["current"] for row in sweep].count(True), 1)
        self.assertEqual(sweep[0]["price_eur"], 90.0)
        support = [row["support_pct"] for row in sweep]
        self.assertEqual(support, sorted(support, reverse=True))
        scores = [row["score"] for row in sweep]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_expensive_offers_suggest_lower_prices_and_a_headliner_fans_asked_for(self):
        levers = run(150)["levers"]
        self.assertLessEqual(len(levers), 3)
        self.assertEqual(levers[0]["kind"], "lower_price")
        self.assertTrue(all(lever["gain"] > 0 for lever in levers))
        headliners = [lever["artist"] for lever in levers if lever["kind"] == "headliner"]
        self.assertEqual(headliners, ["Tyla"])
        self.assertIn("Lower the price from €150 to €120", levers[0]["text"])

    def test_only_artists_fans_mentioned_are_tried_as_headliners(self):
        self.assertEqual(mentioned(PANEL), {"Tyla", "Future"})
        anonymous = build_panel([Message("comment", "Ne vedem acolo", None)], seed=1, profiles=[BEACH])
        result = explore(anonymous, Scenario(150, concept="Beach weekend"), ChoiceModelV2(BEACH), ARTISTS)
        self.assertFalse([lever for lever in result["levers"] if lever["kind"] == "headliner"])

    def test_cheap_offers_show_how_far_the_price_can_rise(self):
        levers = run(20)["levers"]
        raises = [lever for lever in levers if lever["kind"] == "raise_price"]
        self.assertEqual(len(raises), 1)
        self.assertGreaterEqual(raises[0]["gain"], -2)
        self.assertIn("still willing to pay", raises[0]["text"])

    def test_the_worker_adds_levers_to_model_runs_only(self):
        request = {"id": "run", "offer": {"concept": "Beach weekend", "price_eur": 150},
                   "panel": PANEL, "profile": "beach-please-2026"}
        self.assertEqual(len(simulate(request)["levers"]["sweep"]), len(SWEEP))
        with mock.patch.dict(os.environ, {"HACKARTON_SIMULATION": "fixture"}):
            self.assertNotIn("levers", simulate(request))


if __name__ == "__main__":
    unittest.main()
