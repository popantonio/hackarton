import unittest

from simulation import Scenario
from simulation.announcement import fold, offer, parse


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
        self.assertEqual(result, {"artists": [], "prices": [], "price_eur": None, "type": "concept"})

    def test_diacritics_and_aliases_are_ignored_when_matching(self):
        self.assertEqual(fold("Costinești ŞI Ţară"), "costinesti si tara")
        self.assertEqual(parse("Vine MGL la mare")["artists"], ["M.G.L."])
        self.assertEqual(parse("Charlotte de Witte b2b Marco Carola")["artists"], ["Charlotte de Witte", "Marco Carola"])

    def test_offers_prefer_typed_fields_and_need_a_price(self):
        text = "Future headlines. Tickets 182€"
        self.assertEqual(offer(text), {"headliner": "Future", "concept": None, "price_eur": 182.0, "announcement_text": text})
        typed = offer(text, price_eur=150, headliner="Tyla", concept="Beach day")
        self.assertEqual((typed["headliner"], typed["concept"], typed["price_eur"]), ("Tyla", "Beach day", 150))
        self.assertEqual(offer("Silent disco\non the beach", price_eur=20)["concept"], "Silent disco")
        with self.assertRaisesRegex(ValueError, "ticket price"):
            offer("Silent disco on the beach")
        with self.assertRaisesRegex(ValueError, "Paste"):
            offer("   ")
        with self.assertRaisesRegex(ValueError, "2000"):
            offer("x" * 2001, price_eur=10)

    def test_scenarios_carry_the_announcement_and_old_callers_still_work(self):
        made = Scenario(**offer("Future headlines. Tickets 182€"))
        self.assertEqual(made.announcement_text, "Future headlines. Tickets 182€")
        self.assertIsNone(Scenario(35, concept="Open air").announcement_text)
        with self.assertRaises(ValueError):
            Scenario(35, concept="Open air", announcement_text="x" * 2001)


if __name__ == "__main__":
    unittest.main()
