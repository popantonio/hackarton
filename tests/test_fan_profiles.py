import copy
import json
import tempfile
import unittest
from pathlib import Path

from fan_data.profiles import ProfileError, load_profile, load_profiles, profile_ids, to_eur, validate

FESTIVALS = ["beach-please-2026", "nibiru-galaxia-2026", "nibiru-nebula-x-2026"]


class ProfileRegistryTests(unittest.TestCase):
    def test_bundled_festivals_load_and_every_fact_has_a_source(self):
        self.assertEqual(profile_ids(), FESTIVALS)
        for profile in load_profiles():
            with self.subTest(profile=profile["id"]):
                facts = [profile["dates"], profile["ron_per_eur"], *profile["genres"],
                         *profile["artists"], *profile["price_tiers"]]
                self.assertTrue(all(fact["source"].startswith("https://") for fact in facts))
                self.assertTrue(profile["artists"])

    def test_a_new_festival_needs_only_a_new_json_file(self):
        profile = copy.deepcopy(load_profile("beach-please-2026"))
        profile.update(id="new-fest-2027", name="New Fest 2027", artists=[], price_tiers=[], genres=[])
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "new-fest-2027.json").write_text(json.dumps(profile), encoding="utf-8")
            self.assertEqual(profile_ids(Path(directory)), ["new-fest-2027"])
            self.assertEqual(load_profile("new-fest-2027", Path(directory))["name"], "New Fest 2027")

    def test_unknown_profiles_and_bad_files_raise_clear_errors(self):
        with self.assertRaisesRegex(ProfileError, "no such festival profile"):
            load_profile("missing-fest")
        with self.assertRaisesRegex(ProfileError, "profile id"):
            load_profile("../secrets")
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "broken.json").write_text("{", encoding="utf-8")
            with self.assertRaisesRegex(ProfileError, "not valid JSON"):
                load_profile("broken", Path(directory))

    def test_invalid_profiles_name_the_problem(self):
        base = load_profile("beach-please-2026")
        cases = {
            "currency": lambda p: p.update(currency="USD"),
            "source link": lambda p: p["artists"][0].pop("source"),
            "positive number": lambda p: p["price_tiers"][0].update(price=0),
            "number of days": lambda p: p["price_tiers"][0].pop("days"),
            "repeats": lambda p: p["artists"].append(dict(p["artists"][0])),
            "end date": lambda p: p["dates"].update(end="2026-07-01"),
            "invalid id": lambda p: p["youtube"]["video_ids"].append({"id": "short", "title": "x"}),
            "must be a list": lambda p: p.update(genres=None),
        }
        for message, change in cases.items():
            profile = copy.deepcopy(base)
            change(profile)
            with self.subTest(message), self.assertRaisesRegex(ProfileError, message):
                validate(profile)
        with self.assertRaisesRegex(ProfileError, "match the file name"):
            validate(copy.deepcopy(base), "other-fest")

    def test_prices_convert_to_eur_with_the_profile_rate(self):
        galaxia = load_profile("nibiru-galaxia-2026")
        self.assertEqual(to_eur(659, "RON", galaxia), 123.18)
        self.assertEqual(to_eur(182, "EUR", galaxia), 182.0)
        with self.assertRaises(ProfileError):
            to_eur(10, "USD", galaxia)


if __name__ == "__main__":
    unittest.main()
