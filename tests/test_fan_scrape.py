import csv
import hashlib
import hmac
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from fan_data import scrape
from fan_data.importer import import_csv
from fan_data.profiles import load_profile


# Minimized replay of commentThreads.list responses. The examples replace all
# identifiers, page tokens, author details, timestamps and comment text.
# https://issuetracker.google.com/issues/352516299
# https://issuetracker.google.com/issues/377647711
PAGE_ONE = b'''{
  "nextPageToken": "next/2+=",
  "items": [{"snippet": {"topLevelComment": {"id": "test-comment-one", "snippet": {
    "authorChannelId": {"value": "UCabcdefghijklmnopqrstuv"},
    "authorDisplayName": "Test Listener",
    "textDisplay": "Test Listener: @example Great, lineup! https://example.test UCabcdefghijklmnopqrstuv",
    "publishedAt": "2026-01-03T11:00:00Z"
  }}}}]
}'''
PAGE_TWO = b'''{
  "items": [{"snippet": {"topLevelComment": {"id": "test-comment-two", "snippet": {
    "authorChannelId": {"value": "UCabcdefghijklmnopqrstuv"},
    "textDisplay": "Encore!",
    "publishedAt": "2026-01-04T12:00:00Z"
  }}}}]
}'''
DISABLED = b'{"error":{"code":403,"errors":[{"domain":"youtube.commentThread","reason":"commentsDisabled"}]}}'
QUOTA = b'{"error":{"code":403,"errors":[{"domain":"youtube.quota","reason":"quotaExceeded"}]}}'
PROFILE = "beach-please-2026"
AUTHOR = "UCabcdefghijklmnopqrstuv"


def forbidden(payload):
    return HTTPError(scrape.ENDPOINT, 403, "Forbidden", {}, io.BytesIO(payload))


class CollectorTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.folder = Path(directory).resolve()
        self.destination = self.folder / f"{PROFILE}.csv"
        self.enterContext(patch.object(scrape, "DATA_DIR", self.folder))
        self.http = self.enterContext(patch("fan_data.scrape.urlopen"))
        self.enterContext(patch.dict(os.environ, {"YOUTUBE_API_KEY": "test-key", "YOUTUBE_AUTHOR_SALT": "test-salt"}))

    def run_cli(self, *args):
        output, diagnostics = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(diagnostics):
            status = scrape.main(["--profile", PROFILE, *args])
        return status, output.getvalue(), diagnostics.getvalue()

    def replay(self, *pages):
        self.http.side_effect = [io.BytesIO(page) if isinstance(page, bytes) else page for page in pages]

    def test_profile_collection_follows_pages_and_deduplicates_overlapping_sources(self):
        self.replay(PAGE_ONE, PAGE_TWO, PAGE_TWO, PAGE_TWO)
        status, _, diagnostics = self.run_cli()
        self.assertEqual(status, 0)
        self.assertIn("quota units requested: 4", diagnostics)
        queries = [parse_qs(urlsplit(call.args[0].full_url).query) for call in self.http.call_args_list]
        source = load_profile(PROFILE)["youtube"]
        self.assertEqual([query.get("pageToken") for query in queries], [None, ["next/2+="], None, None])
        self.assertEqual([query["videoId"][0] for query in queries[:3]],
                         [source["video_ids"][i]["id"] for i in (0, 0, 1)])
        self.assertEqual(queries[3]["allThreadsRelatedToChannelId"], [source["channel_ids"][0]["id"]])
        self.assertEqual(queries[0]["textFormat"], ["plainText"])
        self.assertEqual(len(import_csv(self.destination.read_bytes()).messages), 2)

    def test_csv_is_clean_before_import_and_contains_only_the_keyed_identity(self):
        self.replay(PAGE_ONE, PAGE_TWO, PAGE_TWO, PAGE_TWO)
        status, output, diagnostics = self.run_cli()
        self.assertEqual(status, 0)
        raw = self.destination.read_text(encoding="utf-8")
        rows = list(csv.DictReader(io.StringIO(raw)))
        self.assertEqual(list(rows[0]), ["source_type", "text", "timestamp", "author_hash", "collected_at"])
        self.assertEqual(rows[0]["collected_at"], rows[1]["collected_at"])
        expected_hash = hmac.new(b"test-salt", AUTHOR.encode(), hashlib.sha256).hexdigest()
        self.assertEqual([row["author_hash"] for row in rows], [expected_hash, expected_hash])
        self.assertEqual(rows[1]["timestamp"], "2026-01-04T12:00:00+00:00")
        self.assertIn("Great, lineup!", rows[0]["text"])
        for sensitive in (AUTHOR, "Test Listener", "@example", "example.test", "test-key", "test-salt"):
            self.assertNotIn(sensitive, raw + output + diagnostics)

    def test_missing_credentials_fail_before_a_request_or_file_write(self):
        for name in ("YOUTUBE_API_KEY", "YOUTUBE_AUTHOR_SALT"):
            with self.subTest(name=name), patch.dict(os.environ, {name: ""}):
                status, _, diagnostics = self.run_cli()
                self.assertEqual(status, 1)
                self.assertIn(name, diagnostics)
        self.http.assert_not_called()
        self.assertFalse(self.destination.exists())

    def test_collection_cannot_be_redirected_to_an_unmanaged_csv(self):
        other = self.folder.parent / "unmanaged.csv"
        status, _, diagnostic = self.run_cli("--output", str(other))
        self.assertEqual(status, 1)
        self.assertIn("git-ignored collection path", diagnostic)
        self.http.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_delete_is_scoped_repeatable_and_needs_no_credentials(self):
        other = self.folder / "nibiru-galaxia-2026.csv"
        other_partial = self.folder / f".{other.name}.interrupted.tmp"
        other_partial.write_bytes(b"partial from another profile")
        other.write_bytes(b"other profile")
        self.destination.write_bytes(b"collected comments")
        (self.folder / f".{self.destination.name}.interrupted.tmp").write_bytes(b"partial")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(self.run_cli("--delete")[0], 0)
            self.assertEqual(self.run_cli("--delete")[0], 0)
            self.assertEqual(self.run_cli("--delete", "--profile", "../nibiru-galaxia-2026")[0], 1)
        self.assertCountEqual(self.folder.iterdir(), [other, other_partial])
        self.assertEqual(other.read_bytes(), b"other profile")
        self.http.assert_not_called()

    def test_api_errors_report_reason_and_attempts_and_preserve_existing_csv(self):
        self.destination.write_bytes(b"previous collection")
        for payload, reason in ((QUOTA, "quota exhausted"), (DISABLED, "disabled")):
            with self.subTest(reason=reason):
                self.replay(PAGE_ONE, forbidden(payload))
                status, _, diagnostics = self.run_cli()
                self.assertEqual(status, 1)
                self.assertIn(reason, diagnostics)
                self.assertIn("quota units requested: 2", diagnostics)
                self.assertEqual(self.destination.read_bytes(), b"previous collection")
                self.assertEqual(list(self.folder.iterdir()), [self.destination])

    def test_repeated_page_token_fails_without_publishing_a_partial_csv(self):
        self.replay(PAGE_ONE, PAGE_ONE)
        status, _, diagnostics = self.run_cli()
        self.assertEqual(status, 1)
        self.assertIn("repeated page token", diagnostics)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_comments_without_an_author_or_usable_text_are_skipped(self):
        page = json.loads(PAGE_TWO)
        original = page["items"][0]["snippet"]["topLevelComment"]["snippet"]
        for updates in ({"authorChannelId": {}}, {"textDisplay": "@example https://example.test"}):
            with self.subTest(updates=updates), patch.dict(original, updates):
                self.replay(json.dumps(page).encode(), PAGE_ONE, b'{"items":[]}', b'{"items":[]}')
                status, _, _ = self.run_cli()
                self.assertEqual(status, 0)
                rows = list(csv.DictReader(io.StringIO(self.destination.read_text(encoding="utf-8"))))
                self.assertEqual(len(rows), 1)
                self.assertIn("Great, lineup!", rows[0]["text"])

    def test_author_name_in_a_contact_does_not_expose_fragments(self):
        page = json.loads(PAGE_TWO)
        snippet = page["items"][0]["snippet"]["topLevelComment"]["snippet"]
        snippet.update(authorDisplayName="Artist", textDisplay="Artist joined. Meet me at private@artist.test")
        self.replay(json.dumps(page).encode(), PAGE_TWO, PAGE_TWO)
        status, _, _ = self.run_cli()
        self.assertEqual(status, 0)
        rows = list(csv.DictReader(io.StringIO(self.destination.read_text(encoding="utf-8"))))
        self.assertEqual([row["text"] for row in rows], ["joined. Meet me at"])

    def test_profile_with_no_sources_reports_the_problem_without_a_request(self):
        status, _, diagnostics = self.run_cli("--profile", "nibiru-nebula-x-2026")
        self.assertEqual(status, 1)
        self.assertIn("no configured YouTube", diagnostics)
        self.http.assert_not_called()

    def test_channel_id_reconstructed_by_unicode_cleaning_is_removed_before_export(self):
        page = json.loads(PAGE_TWO)
        snippet = page["items"][0]["snippet"]["topLevelComment"]["snippet"]
        snippet["textDisplay"] = "Live updates by " + AUTHOR[:6] + "\u200b" + AUTHOR[6:]
        self.replay(json.dumps(page).encode(), PAGE_TWO, PAGE_TWO)
        status, _, _ = self.run_cli()
        self.assertEqual(status, 0)
        with self.destination.open(encoding="utf-8", newline="") as stream:
            self.assertEqual([row["text"] for row in csv.DictReader(stream)], ["Live updates by"])
