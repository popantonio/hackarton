"""choice-v2: a seeded, uncalibrated choice model that uses evidence-based persona traits.

Every coefficient below is an assumption, not a fit to sales data. Each factor is listed in
docs/simulation.md and has a test for its direction.
"""

import math
import random
import re
from datetime import date
from statistics import NormalDist

from fan_data.profiles import load_profiles, to_eur
from fan_data.signals import artists, fold

from .contracts import Persona, Scenario

DEFAULT_ANCHOR_EUR = 60.0
# Before any factor, this share of fans can afford the festival's current price. Fans who comment
# mostly buy tickets, so the current price sits below most budgets, not at the median.
BASELINE_WILLING = 0.70
BUDGET_SPREAD = 0.45        # log-normal sigma of budgets around their median
MEDIAN_OVER_ANCHOR = math.exp(BUDGET_SPREAD * NormalDist().inv_cdf(BASELINE_WILLING))
SENSITIVITY = {"high": 0.7, "medium": 1.0, "low": 1.3, "unknown": 1.0}
ENGAGEMENT = {"casual": 1.0, "repeat": 1.1, "superfan": 1.25}
FAVORITE_ANNOUNCED = 1.35   # the announcement names an artist this fan mentioned
FAVORITES_MISSING = 0.9     # the fan named artists, but none of them are announced
LINEUP_INTEREST = 1.1       # the fan cares about lineups and the announcement names artists
VALUE_SEGMENT = 0.85
STREAM = 0.5
FAVORITE_LOG_ODDS = 0.5
_STREAM = re.compile(r"\b((live)?stream(ed|ing)?|online|virtual)\b")


def anchor_price(profile: dict | None) -> float:
    """The full-festival price at the cheapest published per-day rate, or €60 without a profile."""
    if not profile or not profile["price_tiers"]:
        return DEFAULT_ANCHOR_EUR
    start, end = (date.fromisoformat(profile["dates"][k]) for k in ("start", "end"))
    days = (end - start).days + 1
    per_day = min(to_eur(t["price"], t["currency"], profile) / t["days"] for t in profile["price_tiers"])
    return round(per_day * days, 2)


class ChoiceModelV2:
    name = "choice-v2"

    def __init__(self, profile: dict | None = None):
        self.profile = profile
        self.anchor = anchor_price(profile)
        self._profiles = [profile] if profile else load_profiles()
        self._announced_cache: dict[Scenario, frozenset[str]] = {}

    def announced(self, scenario: Scenario) -> frozenset[str]:
        """Artists named by the headliner field or the announcement, matched against profiles."""
        if scenario not in self._announced_cache:
            from simulation.announcement import parse  # imports this module

            text = "\n".join(filter(None, (scenario.headliner, scenario.announcement_text)))
            named = set(artists(text, self._profiles))
            if scenario.announcement_text:
                named.update(parse(scenario.announcement_text, self._profiles)["unlisted_artists"])
            if scenario.headliner:
                named.add(scenario.headliner)
            self._announced_cache[scenario] = frozenset(named)
        return self._announced_cache[scenario]

    def respond(self, run_id: str, scenario: Scenario, batch: list[Persona]) -> list[dict]:
        return [self._draw(run_id, scenario, person) for person in batch]

    def budget_factors(self, scenario: Scenario, person: Persona) -> dict[str, float]:
        """Multipliers on the persona's budget, keyed by the documented factor name."""
        traits = person.traits
        announced = self.announced(scenario)
        offer = fold(" ".join(filter(None, (scenario.concept, scenario.announcement_text))))
        factors = {}
        if _STREAM.search(offer):
            factors["stream"] = STREAM
        if person.segment_id == "value":
            factors["value_segment"] = VALUE_SEGMENT
        if traits:
            factors["price_sensitivity"] = SENSITIVITY[traits.price_sensitivity]
            factors["engagement"] = ENGAGEMENT[traits.engagement_level]
            favorites = {fold(a) for a in traits.mentioned_artists}
            hits = favorites & {fold(a) for a in announced}
            if hits:
                factors["favorite_announced"] = FAVORITE_ANNOUNCED
            elif favorites and announced:
                factors["favorites_missing"] = FAVORITES_MISSING
            if announced and "lineup_headliners" in traits.core_interests:
                factors["lineup_interest"] = LINEUP_INTEREST
        elif announced and person.segment_id == "lineup":
            factors["favorite_announced"] = 1.2
        return factors

    def _objection(self, person: Persona, budget: float, price: float, factors: dict) -> str:
        traits = person.traits
        interests = set(traits.core_interests) if traits else set()
        if budget < price:
            return "price"
        if "favorites_missing" in factors or (person.segment_id == "lineup" and "favorite_announced" not in factors):
            return "lineup"
        if person.segment_id == "access" or "travel_camping" in interests:
            return "access"
        if person.segment_id == "experience" or "sound_production" in interests or "safety_crowd" in interests:
            return "experience"
        return "timing" if person.segment_id == "general" else "other"

    def _draw(self, run_id: str, scenario: Scenario, person: Persona) -> dict:
        # Common random numbers keep comparisons paired across prices, offers and retries.
        rng = random.Random(person.persona_id)
        budget = self.anchor * MEDIAN_OVER_ANCHOR * rng.lognormvariate(0, BUDGET_SPREAD)
        factors = self.budget_factors(scenario, person)
        for value in factors.values():
            budget *= value
        offer = (scenario.headliner or "", scenario.concept or "", scenario.announcement_text or "")
        taste = random.Random(str((person.persona_id, offer))).gauss(0, 0.2)
        budget = round(budget * math.exp(taste), 2)
        interest = {"question": -0.3, "statement": 0, "exclamation": 0.3}[person.expression]
        if "favorite_announced" in factors:
            interest += FAVORITE_LOG_ODDS
        log_odds = interest + 4 * (1 - scenario.price_eur / max(0.01, budget))
        support = rng.random() < 1 / (1 + math.exp(-max(log_odds, -100)))
        objection = None if support else self._objection(person, budget, scenario.price_eur, factors)
        return {
            "run_id": run_id, "persona_id": person.persona_id, "segment_id": person.segment_id,
            "support": support, "objection": objection, "max_wtp_eur": budget,
        }
