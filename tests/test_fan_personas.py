import copy
import json
import unittest
from collections import Counter

from fan_data.importer import Message
from fan_data.panel import build_panel
from fan_data.profiles import load_profiles
from simulation.contracts import read_panel

ANA, BOGDAN, CHRIS = "a" * 64, "b" * 64, "c" * 64


def message(text, author=None, source="comment"):
    return Message(source, text, None, author)


MESSAGES = [
    *(message(text, ANA) for text in (
        "Abia aștept să-l văd pe Future!", "Prețul e prea scump anul ăsta", "Vine și Tyla?",
        "Unde e camping-ul?", "Future e cap de afiș, frate")),
    message("Worth every euro, take my money", BOGDAN),
    message("Who else is coming for Playboi Carti?", BOGDAN),
    message("Sunetul a fost incredibil", CHRIS),
    message("Ne vedem acolo"),
    message("Ne vedem acolo"),
]


class PersonaPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.panel = build_panel(MESSAGES, seed=3, profiles=load_profiles())
        cls.traits = Counter(json.dumps(p["traits"], sort_keys=True) for p in cls.panel["personas"])

    def backing(self, summary_start):
        found = [json.loads(t) for t in self.traits if json.loads(t)["evidence_summary"].startswith(summary_start)]
        self.assertEqual(len(found), 1, summary_start)
        return found[0]

    def test_messages_from_one_author_become_one_evidence_based_fan(self):
        self.assertEqual(self.panel["author_count"], 5)
        self.assertEqual(self.panel["sample_size"], 10)
        ana = self.backing("Superfan")
        self.assertEqual(ana["language"], "ro")
        self.assertEqual(ana["mentioned_artists"], ["Future", "Tyla"])
        self.assertEqual(ana["price_sensitivity"], "high")
        self.assertIn("travel_camping", ana["core_interests"])
        self.assertEqual(ana["evidence_summary"],
                         "Superfan fan · writes in Romanian · interested in lineup headliners, pricing, travel camping"
                         " · mentions Future, Tyla · high price sensitivity")

    def test_each_trait_comes_from_that_authors_own_messages(self):
        bogdan = self.backing("Repeat")
        self.assertEqual((bogdan["language"], bogdan["price_sensitivity"]), ("en", "low"))
        self.assertEqual(bogdan["mentioned_artists"], ["Playboi Carti"])
        casual = [json.loads(t) for t in self.traits if json.loads(t)["engagement_level"] == "casual"]
        self.assertTrue(casual)
        self.assertTrue(all(t["mentioned_artists"] == [] for t in casual))
        self.assertTrue(all(t["price_sensitivity"] == "unknown" for t in casual))

    def test_segments_weigh_authors_not_messages(self):
        segments = {s["segment_id"]: s for s in self.panel["segments"]}
        self.assertEqual(sum(s["author_count"] for s in segments.values()), 5)
        self.assertEqual(sum(s["persona_count"] for s in segments.values()), 2000)
        self.assertEqual(segments["general"]["author_count"], 2)
        self.assertEqual(segments["general"]["persona_count"], 800)

    def test_no_text_or_author_hash_reaches_the_panel(self):
        exported = json.dumps(self.panel, ensure_ascii=False)
        for secret in (ANA, BOGDAN, CHRIS, "prea scump", "camping-ul", "take my money", "Ne vedem"):
            self.assertNotIn(secret, exported)

    def test_the_same_input_and_seed_reproduce_the_panel_in_any_order(self):
        again = build_panel(list(reversed(MESSAGES)), seed=3, profiles=load_profiles())
        self.assertEqual(again, self.panel)

    def test_the_simulation_reads_traits_and_rejects_unknown_labels(self):
        _, people = read_panel(self.panel)
        person = next(iter(people.values()))
        self.assertIsNotNone(person.traits)
        bad = copy.deepcopy(self.panel)
        bad["personas"][0]["traits"]["language"] = "klingon"
        with self.assertRaisesRegex(ValueError, "Unexpected persona traits"):
            read_panel(bad)
        old = copy.deepcopy(self.panel)
        for persona in old["personas"]:
            del persona["traits"]
        self.assertIsNone(next(iter(read_panel(old)[1].values())).traits)


class FanNamedArtistTests(unittest.TestCase):
    def test_artists_outside_the_profile_count_when_several_fans_name_them(self):
        messages = [message("Vin doar pentru Travis Scott", ANA), message("Și eu vin pentru Travis Scott", BOGDAN),
                    message("Abia aștept să-l văd pe Future", CHRIS), message("Am auzit de Azteca", "d" * 64)]
        panel = build_panel(messages, seed=3, profiles=[p for p in load_profiles() if p["id"] == "beach-please-2026"])
        named = Counter(a for p in panel["personas"] for a in p["traits"]["mentioned_artists"])
        self.assertEqual(set(named), {"Travis Scott", "Future"})
        self.assertEqual({p["segment_id"] for p in panel["personas"] if p["traits"]["mentioned_artists"]}, {"lineup"})


if __name__ == "__main__":
    unittest.main()
