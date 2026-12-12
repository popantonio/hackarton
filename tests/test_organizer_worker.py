import os
import unittest
from pathlib import Path
from unittest import mock

from demo.fixture_worker import import_audience, simulate

SAMPLES = Path(__file__).resolve().parents[1] / "fan_data" / "samples"


def audience():
    files = [(name, (SAMPLES / name).read_bytes()) for name in ("comments.csv", "livestream_chat.csv")]
    return import_audience(files)["panel"]


class OrganizerWorkerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = audience()

    def run_offer(self, **offer):
        return simulate({"id": "run-test", "offer": offer, "panel": self.panel})

    def test_the_choice_model_answers_by_default(self):
        result = self.run_offer(concept="Open-air summer show", price_eur=48)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["provider"], "choice-v2")
        self.assertEqual(result["overall"]["support_count"], 2000)

    def test_a_higher_price_lowers_support_and_the_share_willing_to_pay(self):
        low = self.run_offer(concept="Open-air summer show", price_eur=30)["overall"]
        high = self.run_offer(concept="Open-air summer show", price_eur=90)["overall"]
        self.assertGreater(low["hype_pct"], high["hype_pct"])
        self.assertGreater(low["at_or_above_pct"], high["at_or_above_pct"])

    def test_a_named_headliner_raises_what_lineup_fans_would_pay(self):
        def lineup(result):
            return next(row for row in result["segments"] if row["segment_id"] == "lineup")

        without = lineup(self.run_offer(concept="Open-air summer show", price_eur=60))
        named = lineup(self.run_offer(headliner="Night Tram", concept="Open-air summer show", price_eur=60))
        self.assertGreater(named["median_wtp_eur"], without["median_wtp_eur"])

    def test_the_chosen_festival_sets_the_starting_budget_and_artist_list(self):
        def median(profile):
            return simulate({"id": "run-test", "offer": {"concept": "Summer weekend", "price_eur": 80},
                             "panel": self.panel, "profile": profile})["overall"]["median_wtp_eur"]

        self.assertGreater(median("beach-please-2026"), median("nibiru-nebula-x-2026"))
        beach = import_audience([("fans.csv", "source_type,text\ncomment,Future la mare!\n".encode())],
                                "beach-please-2026")["panel"]
        nebula = import_audience([("fans.csv", "source_type,text\ncomment,Future la mare!\n".encode())],
                                 "nibiru-nebula-x-2026")["panel"]
        self.assertEqual(beach["personas"][0]["traits"]["mentioned_artists"], ["Future"])
        self.assertEqual(nebula["personas"][0]["traits"]["mentioned_artists"], [])

    def test_the_fixture_still_replays_fixed_answers_on_request(self):
        with mock.patch.dict(os.environ, {"HACKARTON_SIMULATION": "fixture"}):
            low = self.run_offer(concept="Open-air summer show", price_eur=30)
            high = self.run_offer(concept="Open-air summer show", price_eur=90)
        self.assertEqual(low["provider"], "fixture")
        self.assertEqual(low["overall"]["hype_pct"], high["overall"]["hype_pct"])


if __name__ == "__main__":
    unittest.main()
