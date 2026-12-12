import copy
import json
import unittest

from simulation import Scenario, SimulationRun
from simulation.providers import ChoiceModelV2
from simulation.reactions import MAX_GROUPS, describe
from tests.test_simulation_levers import BEACH, PANEL, TEXTS


def responses(panel, price=150):
    run = SimulationRun(panel, Scenario(price, headliner="Future", concept="Beach weekend"), ChoiceModelV2(BEACH))
    run.execute()
    return run.report(details=True)["responses"]


class ReactionTests(unittest.TestCase):
    def test_groups_are_described_from_their_own_numbers(self):
        rows = responses(PANEL)
        groups = describe(PANEL, rows)
        self.assertTrue(0 < len(groups) <= MAX_GROUPS)
        self.assertEqual([g["persona_count"] for g in groups], sorted((g["persona_count"] for g in groups), reverse=True))
        lineup = next(g for g in groups if g["segment_id"] == "lineup")
        self.assertEqual((lineup["engagement_level"], lineup["language"]), ("casual", "ro"))
        self.assertEqual(lineup["mentioned_artists"], ["Tyla", "Future"])
        self.assertTrue(lineup["text"].startswith("One-time commenters writing in Romanian in the lineup segment ("))
        self.assertIn(f"{lineup['favorable_pct']:.0f}% favorable", lineup["text"])
        value = next(g for g in groups if g["segment_id"] == "value")
        self.assertEqual(value["top_objection"], "price")
        self.assertLess(value["favorable_pct"], lineup["favorable_pct"])

    def test_no_fan_text_is_quoted(self):
        exported = json.dumps(describe(PANEL, responses(PANEL)), ensure_ascii=False)
        for text in TEXTS:
            self.assertNotIn(text, exported)

    def test_small_groups_are_left_out_and_old_panels_group_by_segment(self):
        old = copy.deepcopy(PANEL)
        for persona in old["personas"]:
            del persona["traits"]
        groups = describe(old, responses(old))
        self.assertTrue(all(g["engagement_level"] is None for g in groups))
        self.assertTrue(all(g["share_pct"] >= 5 for g in groups))
        self.assertTrue(groups[0]["text"].startswith("Fans in the "))


if __name__ == "__main__":
    unittest.main()
