import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Barrier

from fan_data.importer import UploadError
from fan_data.store import AudienceStore, NotFoundError

COMMENTS = b"source_type,text\ncomment,HiddenMarker budget @private\ncomment,\n"
CHAT = b"source_type,text\nlivestream_chat,Love the band!\n"


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.path = Path(temp) / "audiences.db"
        self.store = self.enterContext(self.open_store())

    def open_store(self, workspace="one", organizer="alice"):
        return AudienceStore(self.path, workspace_id=workspace, organizer_id=organizer)

    def rows(self, sql):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute(sql).fetchall()

    def permitted(self, data):
        uid = self.store.upload(data)["upload_id"]
        self.store.grant_permission(uid)
        return uid

    def test_bad_upload_never_stored_and_valid_upload_only_stores_cleaned_text(self):
        with self.assertRaises(UploadError):
            self.store.upload(b"source_type,text\ncomment,@private")
        self.assertEqual(self.rows("SELECT * FROM uploads"), [])
        report = self.store.upload(COMMENTS)
        self.assertEqual((report["accepted"], report["skipped"]), (1, 1))
        self.assertNotIn("HiddenMarker", json.dumps(report))
        self.assertNotIn(b"private", self.path.read_bytes())
        messages = json.loads(self.rows("SELECT messages FROM uploads")[0][0])
        self.assertEqual(messages, [
            {"source_type": "comment", "text": "HiddenMarker budget", "timestamp": None}
        ])

    def test_permission_is_persistent_per_upload_and_records_the_first_organizer(self):
        first = self.permitted(COMMENTS)
        second = self.store.upload(CHAT)["upload_id"]
        with self.assertRaises(PermissionError):
            self.store.generate([first, second], seed=9)
        self.assertEqual(self.rows("SELECT * FROM panels"), [])
        with self.open_store(organizer="bob") as reopened:
            self.assertIsNone(reopened.get_upload(second)["permission"])
            grant = reopened.grant_permission(second)["permission"]
            self.assertEqual(grant["granted_by"], "bob")
            self.assertIsNotNone(datetime.fromisoformat(grant["granted_at"]).tzinfo)
            saved = reopened.generate([first, second], seed=9)
        self.assertEqual(self.store.grant_permission(second)["permission"], grant)
        self.assertEqual(self.store.get_panel(saved["panel_id"]), saved)
        self.assertEqual(saved["panel"], self.store.generate([second, first], seed=9)["panel"])
        self.assertNotIn("HiddenMarker", json.dumps(saved))

    def test_author_hash_is_stored_with_its_message_and_removed_on_deletion(self):
        digest = "abcdef01" * 8
        uid = self.permitted(f"source_type,text,author_hash\ncomment,Great lineup,{digest}\n".encode())
        messages = json.loads(self.rows("SELECT messages FROM uploads")[0][0])
        self.assertEqual(messages[0]["author_hash"], digest)
        with self.open_store() as reopened:
            self.assertNotIn(digest, json.dumps(reopened.get_upload(uid)))
            self.assertNotIn(digest, json.dumps(reopened.generate([uid], seed=9)))
            self.assertEqual(reopened.delete_upload(uid)["deleted_messages"], 1)
        self.assertEqual(self.rows("SELECT messages FROM uploads"), [])
        self.assertNotIn(digest.encode(), self.path.read_bytes())

    def test_missing_and_duplicate_inputs_do_not_create_panels(self):
        uid = self.permitted(COMMENTS)
        for inputs in ([], [uid, uid]):
            with self.assertRaises(ValueError):
                self.store.generate(inputs, seed=1)
        with self.assertRaises(NotFoundError):
            self.store.generate([uid, "missing"], seed=1)
        self.assertEqual(self.rows("SELECT * FROM panels"), [])

    def test_other_workspace_cannot_read_grant_mix_or_delete(self):
        uid = self.permitted(COMMENTS)
        panel_id = self.store.generate([uid], seed=42)["panel_id"]
        with self.open_store("two", "carol") as other:
            own = other.upload(CHAT)["upload_id"]
            other.grant_permission(own)
            for operation in (other.get_upload, other.grant_permission, other.delete_upload):
                with self.subTest(operation=operation), self.assertRaises(NotFoundError):
                    operation(uid)
            with self.assertRaises(NotFoundError):
                other.get_panel(panel_id)
            with self.assertRaises(NotFoundError):
                other.generate([own, uid], seed=42)
            other.generate([own], seed=42)
            other.delete_upload(own)
        self.assertEqual(self.store.get_panel(panel_id)["upload_ids"], [uid])

    def test_delete_removes_every_dependent_panel_but_keeps_independent_data(self):
        first = self.permitted(COMMENTS)
        second = self.permitted(CHAT)
        mixed = self.store.generate([first, second], seed=9)
        single = self.store.generate([first], seed=1)
        independent = self.store.generate([second], seed=2)
        receipt = self.store.delete_upload(first)
        self.assertCountEqual(receipt["deleted_panel_ids"], [mixed["panel_id"], single["panel_id"]])
        self.assertEqual((receipt["deleted_messages"], receipt["deleted_personas"]), (1, 4000))
        with self.open_store() as reopened:
            with self.assertRaises(NotFoundError):
                reopened.get_upload(first)
            for pid in receipt["deleted_panel_ids"]:
                with self.assertRaises(NotFoundError):
                    reopened.get_panel(pid)
            self.assertEqual(reopened.get_panel(independent["panel_id"]), independent)
            self.assertIsNotNone(reopened.get_upload(second)["permission"])
        self.assertEqual(self.rows("SELECT upload_id FROM uploads"), [(second,)])
        self.assertEqual(self.rows("SELECT upload_id FROM panel_inputs"), [(second,)])
        self.assertEqual(self.rows("SELECT panel_id FROM panels"), [(independent["panel_id"],)])
        self.assertNotIn(b"HiddenMarker", self.path.read_bytes())

    def test_concurrent_delete_cannot_leave_orphan_personas(self):
        uid = self.permitted(COMMENTS)
        start = Barrier(2, timeout=10)

        def generate():
            with self.open_store() as worker:
                start.wait()
                try:
                    return worker.generate([uid], seed=42)["panel_id"]
                except NotFoundError:
                    return None  # The deletion committed first.

        with ThreadPoolExecutor(max_workers=1) as pool:
            generated = pool.submit(generate)
            start.wait()
            receipt = self.store.delete_upload(uid)
            panel_id = generated.result()
        self.assertEqual(receipt["deleted_panel_ids"], [panel_id] if panel_id else [])
        self.assertEqual(self.rows("SELECT * FROM panels"), [])
        self.assertEqual(self.rows("SELECT * FROM panel_inputs"), [])
        self.assertEqual(self.rows("SELECT * FROM uploads"), [])
