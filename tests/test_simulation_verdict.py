import os
import unittest
from unittest import mock

from demo.fixture_worker import simulate
from fan_data.importer import Message
from fan_data.panel import build_panel
from fan_data.profiles import load_profiles
from simulation import Scenario, SimulationRun
from simulation.providers import ChoiceModelV2
from simulation.verdict import assess, decide

TEXTS = ["Prea scump!", "Abia aștept line-up-ul", "Unde e cazarea?", "Sunetul a fost top",
         "Future la mare!", "Merită fiecare leu", "Ne vedem acolo", "Who is headlining?"]


def panel_with(authors: int, per_author: int = 1) -> dict:
    messages = [Message("comment", TEXTS[(a + m) % len(TEXTS)] + f" {m}", None, f"{a:064x}")
                for a in range(authors) for m in range(per_author)]
    return build_panel(messages, seed=5, profiles=load_profiles())


def verdict_for(panel: dict, price: float) -> dict:
    scenario = Scenario(price, concept="Beach festival")
    run = SimulationRun(panel, scenario, ChoiceModelV2())
    run.execute()
    return assess(panel, run.report(details=True)["responses"], price)


class VerdictTests(unittest.TestCase):
    def test_thresholds(self):
        self.assertEqual(decide(70, 55), "GO")
        self.assertEqual(decide(70, 45), "REVISE")
        self.assertEqual(decide(50, 45), "REVISE")
        self.assertEqual(decide(39.9, 30), "NO-GO")

    def test_cheap_offers_score_higher_and_expensive_ones_lower(self):
        panel = panel_with(40)
        cheap, steep = verdict_for(panel, 20), verdict_for(panel, 400)
        self.assertGreater(cheap["score"], steep["score"])
        self.assertEqual(cheap["verdict"], "GO")
        self.assertEqual(steep["verdict"], "NO-GO")
        self.assertLessEqual(cheap["range"][0], cheap["score"])
        self.assertGreaterEqual(cheap["range"][1], cheap["score"])

    def test_ranges_widen_with_fewer_authors_and_few_authors_are_flagged(self):
        few, many = verdict_for(panel_with(8), 60), verdict_for(panel_with(160), 60)
        self.assertGreater(few["range"][1] - few["range"][0], many["range"][1] - many["range"][0])
        self.assertIn("Only 8 real authors", few["warning"])
        self.assertIsNone(many["warning"])
        self.assertEqual(many["author_count"], 160)

    def test_core_fans_count_when_present(self):
        verdict = verdict_for(panel_with(20, per_author=3), 60)
        self.assertIsNotNone(verdict["components"]["core_support"]["value"])

    def test_panels_without_author_refs_warn_that_the_range_is_too_narrow(self):
        panel = panel_with(12)
        for persona in panel["personas"]:
            del persona["author_ref"]
        self.assertIn("no author references", verdict_for(panel, 60)["warning"])

    def test_the_organizer_worker_adds_a_verdict_only_to_model_runs(self):
        panel = panel_with(30)
        request = {"id": "run", "offer": {"concept": "Beach festival", "price_eur": 60}, "panel": panel}
        self.assertIn(simulate(request)["verdict"]["verdict"], ("GO", "REVISE", "NO-GO"))
        with mock.patch.dict(os.environ, {"HACKARTON_SIMULATION": "fixture"}):
            self.assertNotIn("verdict", simulate(request))


if __name__ == "__main__":
    unittest.main()
