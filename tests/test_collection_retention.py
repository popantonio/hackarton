import json
import sqlite3
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from demo.fixture_worker import import_audience
from fan_data import retention
from fan_data.importer import UploadError, import_csv
from fan_data.panel import build_panel
from fan_data.store import AudienceStore

COLLECTED = datetime(2026, 6, 1, 12, tzinfo=timezone.utc)
CUTOFF = COLLECTED + timedelta(days=30)
DIGEST = "0123456789abcdef" * 4
LEGACY_HEADER = "source_type,text,timestamp,author_hash"
ORDINARY = b"source_type,text,timestamp\ncomment,Great lineup!,2001-01-01\n"


def collection_csv(stamp):
    return (f"{LEGACY_HEADER},collected_at\n"
            f"comment,Great lineup!,2001-01-01T10:00:00Z,{DIGEST},{stamp}\n").encode()


class CollectionRetentionTests(unittest.TestCase):
    def setUp(self):
        self.clock = self.enterContext(patch.object(retention, "utc_now", return_value=COLLECTED))
        self.csv = collection_csv(COLLECTED.isoformat())
        self.db = Path(self.enterContext(TemporaryDirectory())) / "pilot.db"

    def open_store(self):
        return AudienceStore(self.db, workspace_id="festival", organizer_id="organizer")

    def test_collection_time_survives_upload_and_is_rechecked_before_every_new_panel(self):
        with self.open_store() as store:
            ids = [store.upload(data)["upload_id"] for data in (ORDINARY, self.csv)]
            for uid in ids:
                store.grant_permission(uid)
        with self.open_store() as reopened:
            self.clock.return_value = CUTOFF - timedelta(microseconds=1)
            saved = reopened.generate(ids, seed=7)
            self.assertEqual(saved["panel"]["sample_size"], 2)
            self.clock.return_value = CUTOFF
            with self.assertRaisesRegex(UploadError, "expired"):
                reopened.generate(ids, seed=8)
            self.assertEqual(reopened.get_panel(saved["panel_id"]), saved)
            self.assertEqual(reopened.generate(ids[:1], seed=8)["panel"]["sample_size"], 1)

    def test_copy_and_rename_cannot_reset_age_in_the_organizer(self):
        result = import_audience([("renamed.csv", self.csv)])
        self.assertEqual(result["panel"]["sample_size"], 1)
        self.clock.return_value = CUTOFF + timedelta(days=1)
        result = import_audience([("ordinary.csv", ORDINARY), ("renamed.csv", self.csv)])
        self.assertIn("expired", result["report"]["error"])
        self.assertNotIn("panel", result)

    def test_direct_panel_generation_rechecks_previously_imported_messages(self):
        messages = import_csv(self.csv).messages
        self.clock.return_value = CUTOFF
        with self.assertRaisesRegex(UploadError, "expired"):
            build_panel(messages, seed=42)

    def test_missing_invalid_naive_and_future_collection_dates_fail_closed(self):
        for stamp in ("", "broken", "2026-06-01", "2026-06-01T12:00:01Z"):
            with self.subTest(stamp=stamp), self.assertRaisesRegex(UploadError, "collection date"):
                import_csv(collection_csv(stamp))
        truncated = collection_csv("").rstrip(b",\r\n")
        with self.assertRaisesRegex(UploadError, "collection date"):
            import_csv(truncated)

    def test_old_collector_csv_uses_publication_as_a_conservative_lower_bound(self):
        data = f"{LEGACY_HEADER}\ncomment,Old export,{COLLECTED.isoformat()},{DIGEST}\n".encode()
        self.assertEqual(import_audience([("custom.csv", data)])["panel"]["sample_size"], 1)
        self.clock.return_value = CUTOFF
        with self.assertRaisesRegex(UploadError, "expired"):
            import_csv(data)

    def test_old_database_cannot_supply_an_expired_collector_upload(self):
        with self.open_store() as store:
            uid = store.upload(self.csv)["upload_id"]
            store.grant_permission(uid)
        legacy = [{"source_type": "comment", "text": "Encore", "author_hash": DIGEST,
                   "timestamp": COLLECTED.isoformat()}]
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("UPDATE uploads SET messages = ? WHERE upload_id = ?", (json.dumps(legacy), uid))
        with self.open_store() as reopened:
            self.assertEqual(reopened.generate([uid], seed=1)["panel"]["sample_size"], 1)
            self.clock.return_value = CUTOFF
            with self.assertRaisesRegex(UploadError, "expired"):
                reopened.generate([uid], seed=1)
