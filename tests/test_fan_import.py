import json
import unittest
from pathlib import Path

from fan_data.importer import Message, UploadError, import_csv

SAMPLES = Path(__file__).resolve().parents[1] / "fan_data" / "samples"


class ImportTests(unittest.TestCase):
    def test_examples_are_ready_to_upload(self):
        for source, file, count in (
            ("comment", "comments.csv", 12),
            ("livestream_chat", "livestream_chat.csv", 8),
        ):
            with self.subTest(file=file):
                result = import_csv((SAMPLES / file).read_bytes())
                self.assertEqual(result.report, {"accepted": count, "skipped": 0, "errors": []})
                self.assertEqual({m.source_type for m in result.messages}, {source})
                self.assertTrue(any("," in m.text for m in result.messages))
                self.assertTrue(any(m.timestamp is None for m in result.messages))

    def test_bom_quoted_multiline_fields_and_physical_error_lines(self):
        data = (
            '\ufefftext,source_type,ignored\r\n'
            '"€50, ""early""\r\nbird", comment ,@private\r\n'
            'nope,other,@private\r\n'
            ' ,comment,\r\n'
            '🔥,livestream_chat,\r\n'
            '\r\n'
            'oops,comment,extra,comma\r\n'
        )
        result = import_csv(data.encode())
        self.assertEqual(result.messages, [
            Message("comment", '€50, "early" bird', None),
            Message("livestream_chat", "🔥", None),
        ])
        self.assertEqual(result.report["skipped"], 4)
        self.assertEqual([e["line"] for e in result.errors], [4, 5, 7, 8])
        self.assertTrue(all(e["reason"] for e in result.errors))
        self.assertNotIn("private", json.dumps(result.report))

    def test_timestamp_is_optional_and_cannot_smuggle_contact_text(self):
        result = import_csv(
            b"source_type,text,timestamp\ncomment,hi,2026-01-03T11:00:00Z\n"
            b"comment,hello,@secret\ncomment,hey\n"
        )
        self.assertEqual([m.timestamp for m in result.messages],
                         ["2026-01-03T11:00:00+00:00", None, None])

    def test_author_hash_is_optional_per_message(self):
        digest = "0123456789abcdef" * 4
        result = import_csv((
            "text,source_type,author_hash\n"
            f"Great lineup,comment,{digest}\n"
            "Ready!,livestream_chat,\n"
            "See you there,comment\n"
        ).encode())
        self.assertEqual([m.author_hash for m in result.messages], [digest, None, None])
        self.assertEqual(result.report, {"accepted": 3, "skipped": 0, "errors": []})

    def test_invalid_author_hash_skips_only_its_row_and_reports_its_start_line(self):
        digest = "abcdef01" * 8
        for invalid in (digest.upper(), digest[:-1], digest + "a", "g" * 64,
                        "０" * 64, " " + digest, digest + " ", " ", "@private"):
            with self.subTest(invalid=invalid):
                result = import_csv((
                    'source_type,text,author_hash\n'
                    'comment,"First\nmessage",\n'
                    f'comment,"Second\nmessage",{invalid}\n'
                    f'comment,Third message,{digest}\n'
                ).encode())
                self.assertEqual([m.text for m in result.messages], ["First message", "Third message"])
                self.assertEqual([e["line"] for e in result.errors], [4])
                self.assertIn("author_hash", result.errors[0]["reason"])
                self.assertNotIn("@private", json.dumps(result.report))

    def test_contacts_removed_before_any_analysis(self):
        result = import_csv((
            "source_type,text\n"
            "comment,@dj.fan Hi name+test@example.com +40 (721) 123-456 ext 9\n"
            "livestream_chat,＠händle_3 https://example.org/@name see you www.example.net\n"
            "comment,@fr\u200biend\n"
            "comment,(123) 456-7890\n"
            "comment,<@!12345>\n"
        ).encode())
        self.assertEqual([m.text for m in result.messages], ["Hi", "see you"])
        self.assertEqual(result.report["skipped"], 3)

    def test_contact_links_do_not_create_messages_or_contribute_topic_words(self):
        result = import_csv((
            "source_type,text\n"
            "comment,instagram.com/price\n"
            "comment,mailto:fixture@example.org\n"
            "comment,tel:+1 202 555 0100\n"
            "comment,o'reilly@example.net\n"
            "comment,music@www.example.org\n"
            "comment,@band#1234\n"
            "comment,see you 2026-07-12! x.com/headliner\n"
        ).encode())
        self.assertEqual([m.text for m in result.messages], ["see you 2026-07-12!"])
        self.assertEqual(result.report["skipped"], 6)

    def test_no_usable_rows_preserves_safe_reasons(self):
        with self.assertRaisesRegex(UploadError, "No usable rows") as error:
            import_csv(b"source_type,text\nsecret,private\ncomment,  \ncomment,@private")
        report = error.exception.report
        assert report is not None
        self.assertEqual((report["accepted"], report["skipped"]), (0, 3))
        self.assertIn("source_type", report["errors"][0]["reason"])
        self.assertNotIn("private", json.dumps(report))
        self.assertNotIn("secret", json.dumps(report))

    def test_invalid_files_fail_as_a_whole(self):
        for data, reason in (
            (b"", "source_type, text"),
            (b"text\nhello", "source_type"),
            (b"source_type\ncomment", "text"),
            (b"text,text,source_type", "unique"),
            (b"source_type,text\ncomment,hello\ncomment,\xff", "UTF-8"),
            (b'source_type,text\ncomment,hello\ncomment,"oops', "line 3"),
            (b"source_type,text\n", "No usable rows"),
        ):
            with self.subTest(data=data), self.assertRaisesRegex(UploadError, reason):
                import_csv(data)
