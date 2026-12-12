import unittest
from dataclasses import replace
from statistics import mean

from fan_data.importer import Message
from fan_data.panel import build_panel
from fan_data.profiles import load_profile, load_profiles
from simulation import Scenario, SimulationRun
from simulation.contracts import Persona, Traits, read_panel
from simulation.providers import ChoiceModelV2
from simulation.choice_v2 import anchor_price

NEUTRAL = Traits("ro", "casual", (), (), "unknown", "Casual fan")


def people(traits=NEUTRAL, segment="general", count=400):
    return [Persona(f"syn_{i:016x}_0001", segment, "event", "statement", traits) for i in range(count)]


def answers(model, scenario, persons):
    return model.respond("run", scenario, persons)


def support(rows):
    return mean(row["support"] for row in rows)


def budget(rows):
    return mean(row["max_wtp_eur"] for row in rows)


class ChoiceV2Tests(unittest.TestCase):
    def setUp(self):
        self.model = ChoiceModelV2()
        self.offer = Scenario(60, concept="Beach festival")

    def test_responses_are_reproducible_per_run_and_persona(self):
        persons = people(count=50)
        self.assertEqual(answers(self.model, self.offer, persons), answers(ChoiceModelV2(), self.offer, persons))

    def test_a_higher_price_lowers_support(self):
        persons = people()
        self.assertGreater(support(answers(self.model, replace(self.offer, price_eur=40), persons)),
                           support(answers(self.model, replace(self.offer, price_eur=90), persons)))

    def test_price_sensitivity_and_engagement_move_budgets(self):
        base = budget(answers(self.model, self.offer, people()))
        high = budget(answers(self.model, self.offer, people(replace(NEUTRAL, price_sensitivity="high"))))
        low = budget(answers(self.model, self.offer, people(replace(NEUTRAL, price_sensitivity="low"))))
        superfan = budget(answers(self.model, self.offer, people(replace(NEUTRAL, engagement_level="superfan"))))
        self.assertLess(high, base)
        self.assertGreater(low, base)
        self.assertGreater(superfan, base)

    def test_announcing_a_fans_artist_raises_support_and_leaving_them_out_lowers_it(self):
        fan = replace(NEUTRAL, mentioned_artists=("Future",))
        persons = people(fan)
        plain = answers(self.model, self.offer, persons)
        future = answers(self.model, Scenario(60, announcement_text="Future vine la mare!", concept="Beach festival"), persons)
        tyla = answers(self.model, Scenario(60, headliner="Tyla", concept="Beach festival"), persons)
        self.assertGreater(support(future), support(plain))
        self.assertLess(budget(tyla), budget(plain))
        self.assertEqual({r["objection"] for r in tyla if not r["support"]} - {"price"}, {"lineup"})

    def test_value_fans_and_streams_get_smaller_budgets(self):
        base = budget(answers(self.model, self.offer, people()))
        self.assertLess(budget(answers(self.model, self.offer, people(segment="value"))), base)
        self.assertLess(budget(answers(self.model, Scenario(60, concept="Livestream concert"), people())), base)

    def test_objections_follow_the_strongest_negative_factor(self):
        travel = people(replace(NEUTRAL, core_interests=("travel_camping",)))
        rows = answers(self.model, Scenario(5, concept="Beach festival"), travel)
        self.assertEqual({r["objection"] for r in rows if not r["support"]}, {"access"})
        expensive = answers(self.model, Scenario(500, concept="Beach festival"), people())
        self.assertEqual({r["objection"] for r in expensive if not r["support"]}, {"price"})

    def test_festival_profiles_set_the_starting_budget(self):
        self.assertEqual(anchor_price(None), 60.0)
        self.assertEqual(anchor_price(load_profile("beach-please-2026")), 182.0)
        beach = budget(answers(ChoiceModelV2(load_profile("beach-please-2026")), self.offer, people()))
        nebula = budget(answers(ChoiceModelV2(load_profile("nibiru-nebula-x-2026")), self.offer, people()))
        self.assertGreater(beach, nebula)

    def test_old_panels_without_traits_still_run(self):
        panel = build_panel([Message("comment", "Great lineup!", None)], seed=1, profiles=load_profiles())
        for persona in panel["personas"]:
            persona.pop("traits")
        _, persons = read_panel(panel)
        result = SimulationRun(panel, self.offer, self.model).execute()
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["provider"], "choice-v2")
        self.assertTrue(all(p.traits is None for p in persons.values()))


if __name__ == "__main__":
    unittest.main()
