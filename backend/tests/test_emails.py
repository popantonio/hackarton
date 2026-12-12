import unittest

from app.reservations.emails import InvalidEmailError, normalize_email


class NormalizeEmailTests(unittest.TestCase):
    def test_variants_of_one_inbox_normalize_to_the_same_address(self):
        variants = [
            "ana.pop@gmail.com", " Ana.Pop@Gmail.com ", "anapop@gmail.com",
            "ana.pop+festival@gmail.com", "a.n.a.pop@googlemail.com",
        ]
        self.assertEqual({normalize_email(v) for v in variants}, {"anapop@gmail.com"})

    def test_plus_tags_are_ignored_but_dots_matter_outside_gmail(self):
        self.assertEqual(normalize_email("Ion+x@Example.RO"), "ion@example.ro")
        self.assertNotEqual(normalize_email("i.on@example.ro"), normalize_email("ion@example.ro"))

    def test_invalid_addresses_are_rejected(self):
        for value in ("", "ana", "ana@", "@example.com", "ana@example", "a b@example.com", "+tag@example.com"):
            with self.subTest(value=value), self.assertRaises(InvalidEmailError):
                normalize_email(value)


if __name__ == "__main__":
    unittest.main()
