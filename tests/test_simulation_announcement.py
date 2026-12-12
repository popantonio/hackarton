import unittest

from fan_data.profiles import load_profile
from simulation import Scenario
from simulation.announcement import fold, offer, parse

BEACH = [load_profile("beach-please-2026")]


class AnnouncementTests(unittest.TestCase):
    def test_romanian_and_english_drops_name_artists_and_convert_lei(self):
        text = "Beach, Please! 2027: FUTURE și Playboi Carti vin la Costinești! Abonament 1.203 lei, VIP 398€"
        result = parse(text)
        self.assertEqual(result["artists"], ["Future", "Playboi Carti"])
        self.assertEqual([(p["amount"], p["currency"]) for p in result["prices"]], [(1203.0, "RON"), (398.0, "EUR")])
        self.assertEqual(result["price_eur"], 224.87)
        self.assertEqual(result["type"], "full_drop")

    def test_the_type_follows_what_the_text_names(self):
        self.assertEqual(parse("Ozuna and Nicky Jam close Galaxia")["type"], "lineup")
        self.assertEqual(parse("Early bird tickets from €49.50 until Friday")["type"], "pricing")
        self.assertEqual(parse("Early bird tickets from €49.50 until Friday")["price_eur"], 49.5)
        self.assertEqual(parse("A silent disco on the beach at sunrise")["type"], "concept")

    def test_years_dates_and_partial_names_are_not_prices_or_artists(self):
        result = parse("Ediția 2027, 8-12 iulie. Futures market talk and Tylan merch")
        self.assertEqual((result["artists"], result["unlisted_artists"], result["prices"], result["type"]),
                         ([], [], [], "concept"))

    def test_diacritics_and_aliases_are_ignored_when_matching(self):
        self.assertEqual(fold("Costinești ŞI Ţară"), "costinesti si tara")
        self.assertEqual(parse("Vine MGL la mare")["artists"], ["M.G.L."])
        self.assertEqual(parse("Charlotte de Witte b2b Marco Carola")["artists"], ["Charlotte de Witte", "Marco Carola"])

    def test_offers_come_from_the_text_alone(self):
        text = "Future headlines. Tickets 182€"
        self.assertEqual(offer(text), {"headliner": "Future", "concept": None, "price_eur": 182.0, "announcement_text": text})
        typed = offer(text, price_eur=150, headliner="Tyla", concept="Beach day")
        self.assertEqual((typed["headliner"], typed["concept"], typed["price_eur"]), ("Tyla", "Beach day", 150))
        self.assertEqual(offer("Silent disco\non the beach", profiles=BEACH),
                         {"headliner": None, "concept": "Silent disco", "price_eur": 182.0,
                          "announcement_text": "Silent disco\non the beach"})
        with self.assertRaisesRegex(ValueError, "Paste"):
            offer("   ")
        with self.assertRaisesRegex(ValueError, "2000"):
            offer("x" * 2001)

    def test_price_changes_apply_to_the_current_price(self):
        cases = {
            "Travis Scott is coming to Beach, Please!. Prices are going up by 15 euros.": (15.0, 197.0),
            "Abonamentul se scumpește cu 100 lei": (18.69, 200.69),
            "Early bird: 20% off this week only": (-36.4, 145.6),
            "Biletele sunt cu 10 euro mai ieftine": (-10.0, 172.0),
        }
        for text, (change, price) in cases.items():
            result = parse(text, BEACH)
            self.assertEqual((result["price_basis"], result["price_change_eur"], result["price_eur"]),
                             ("change", change, price), text)
        stated = parse("Prices go up by €15 to €197", BEACH)
        self.assertEqual((stated["price_basis"], stated["price_eur"]), ("named", 197.0))
        silent = parse("A silent disco on the beach at sunrise", BEACH)
        self.assertEqual((silent["price_basis"], silent["price_eur"], silent["current_price_eur"]), ("current", 182.0, 182.0))
        self.assertEqual(parse("100% hype, see you there", BEACH)["prices"], [])

    def test_headliners_outside_the_lineup_are_named(self):
        result = parse("Big news! Travis Scott and Tyla perform live", BEACH)
        self.assertEqual((result["headliner"], result["artists"], result["unlisted_artists"]),
                         ("Travis Scott", ["Tyla"], ["Travis Scott"]))
        self.assertEqual(parse("Headliner: The Weeknd. Prices go up by €15", BEACH)["unlisted_artists"], ["The Weeknd"])
        self.assertEqual(parse("Travis Scott, Drake și Tyla vin la Costinești", BEACH)["unlisted_artists"],
                         ["Travis Scott", "Drake"])
        for text in ("Beach, Please! returns in 2027", "We are coming back", "Tickets are 20% cheaper"):
            self.assertIsNone(parse(text, BEACH)["headliner"], text)
        self.assertEqual(offer("Travis Scott is coming. Prices up by 15 euros", profiles=BEACH)["headliner"], "Travis Scott")

    def test_scenarios_carry_the_announcement_and_old_callers_still_work(self):
        made = Scenario(**offer("Future headlines. Tickets 182€"))
        self.assertEqual(made.announcement_text, "Future headlines. Tickets 182€")
        self.assertIsNone(Scenario(35, concept="Open air").announcement_text)
        with self.assertRaises(ValueError):
            Scenario(35, concept="Open air", announcement_text="x" * 2001)


if __name__ == "__main__":
    unittest.main()
