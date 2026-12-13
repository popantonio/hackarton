import unittest

from fan_data.profiles import load_profiles
from fan_data.signals import artists, fan_names, fold, interests, language, price_sentiment, prices, topic

RATE = 5.3497


class TopicTests(unittest.TestCase):
    def test_romanian_and_english_messages_share_one_vocabulary(self):
        cases = {
            "Prețul e prea mare pentru un abonament": ("value", "ticket_price"),
            "The price is too high": ("value", "ticket_price"),
            "Când începe presale-ul?": ("value", "early_bird"),
            "Avem reduceri pentru grupuri?": ("value", "discounts"),
            "Cum ajungem cu trenul la Costinești?": ("access", "transport"),
            "Unde găsim cazare aproape?": ("access", "accommodation"),
            "Cine e cap de afiș anul ăsta?": ("lineup", "headliner"),
            "Ce trupe mai vin?": ("lineup", "artists"),
            "Ce piese o să cânte?": ("lineup", "performance"),
            "Sunetul a fost incredibil": ("experience", "production"),
            "Apa la 20 de lei, serios?": ("value", "ticket_price"),
            "Toaletele au fost curate": ("experience", "amenities"),
            "Atmosfera a fost nebună": ("experience", "atmosphere"),
            "Ne vedem acolo": ("general", "event"),
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(topic(text), expected)

    def test_english_words_that_look_romanian_do_not_switch_topics(self):
        self.assertEqual(topic("Drum and bass all night"), ("general", "event"))
        self.assertEqual(topic("Take care, see you there"), ("general", "event"))


class LanguageTests(unittest.TestCase):
    def test_romanian_english_mixed_and_unknown(self):
        self.assertEqual(language("Abia aștept, frate, vin sigur la Beach Please!"), "ro")
        self.assertEqual(language("abia astept frate vin sigur"), "ro")
        self.assertEqual(language("Can't wait for the lineup, this is going to be great"), "en")
        self.assertEqual(language("Lineup-ul e insane, best festival din România, can't wait"), "mixed")
        self.assertEqual(language("🔥🔥🔥"), "unknown")


class InterestAndPriceTests(unittest.TestCase):
    def test_interests_are_multi_label(self):
        self.assertEqual(interests("Cât costă VIP-ul și unde e camping-ul?"),
                         ["pricing", "vip", "travel_camping"])
        self.assertEqual(interests("Security was great and the sound was huge"),
                         ["sound_production", "safety_crowd"])
        self.assertEqual(interests("Ne vedem acolo"), [])

    def test_price_sentiment_reads_complaints_and_shrugs(self):
        self.assertEqual(price_sentiment("E prea scump, e jaf"), "high")
        self.assertEqual(price_sentiment("Nu-mi permit anul ăsta"), "high")
        self.assertEqual(price_sentiment("Way too expensive for 3 days"), "high")
        self.assertEqual(price_sentiment("Merită fiecare leu"), "low")
        self.assertEqual(price_sentiment("Take my money!"), "low")
        self.assertIsNone(price_sentiment("Când e line-up-ul?"))

    def test_prices_in_lei_and_eur_with_romanian_separators(self):
        found = prices("Abonament 1.203 lei, VIP 398€, apa 20 lei, ediția 2027", RATE)
        self.assertEqual([(p["amount"], p["currency"], p["price_eur"]) for p in found],
                         [(1203.0, "RON", 224.87), (398.0, "EUR", 398.0), (20.0, "RON", 3.74)])
        self.assertEqual(prices("€49,50 early bird", RATE)[0]["amount"], 49.5)
        self.assertEqual(prices("8-12 iulie 2027", RATE), [])


class ArtistTests(unittest.TestCase):
    def test_only_profile_artists_are_reported_in_order_of_mention(self):
        profiles = load_profiles()
        self.assertEqual(artists("Vreau Tyla și FUTURE, nu pe Drake", profiles), ["Tyla", "Future"])
        self.assertEqual(artists("MGL a rupt scena", profiles), ["M.G.L."])
        self.assertEqual(artists("Futures and tylas", profiles), [])
        self.assertEqual(fold("Ţară, ŞI, ăîâ"), "tara, si, aia")


class FanNameTests(unittest.TestCase):
    def test_names_several_fans_write_are_found_most_mentioned_first(self):
        authors = [
            ["Vin doar pentru Travis Scott", "Travis Scott și Lil Uzi Vert, nu se poate"],
            ["Bring Travis Scott please", "Cine vine pentru Gunna?"],
            ["Lil Uzi Vert la Costinești!!!", "Am luat Ultra VIP la Beach, Please!"],
            ["Ce zici de Gunna anul ăsta?", "Am luat Ultra VIP"],
            ["Travis Scott e preferatul meu", "Only one fan likes Azteca"],
        ]
        self.assertEqual(fan_names(authors, exclude=["Beach", "Please", "Costinești"]),
                         ["Travis Scott", "Gunna", "Lil Uzi Vert"])

    def test_sentence_openers_and_lone_mentions_are_not_names(self):
        authors = [["Abia aștept vara", "Sunetul e top"], ["Abia aștept!", "Sunetul a fost prea încet"],
                   ["Merită banii"], ["Merită fiecare leu"]]
        self.assertEqual(fan_names(authors), [])
        self.assertEqual(fan_names([["I love Azteca"], ["Azteca rules"]], min_authors=3), [])


if __name__ == "__main__":
    unittest.main()
