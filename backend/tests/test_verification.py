import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app.db import open_database
from app.deps import SCHEMA
from app.main import create_app
from app.reservations import store, verification
from app.settings import Settings

from .helpers import CAMPAIGN_KEYS, DEADLINE, START, FixedClock, campaign_headers


class VerificationTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(temp) / "api.db"
        self.clock = FixedClock()
        self.settings = Settings(database=self.database, campaign_keys=CAMPAIGN_KEYS, public_url="http://fans.test")
        self.client = self.enterContext(TestClient(create_app(self.settings, clock=self.clock)))
        self.slug = self.publish(target=2)

    def publish(self, target):
        body = {"run_id": "fixture-v1", "scenario": {"concept": "Open Air", "price_eur": 35}, "target": target,
                "deadline": DEADLINE.isoformat()}
        draft = self.client.post("/api/campaigns", json=body, headers=campaign_headers()).json()
        return self.client.post(f"/api/campaigns/{draft['id']}/publish", headers=campaign_headers()).json()["public_slug"]

    def reserve(self, email):
        response = self.client.post(f"/api/public/campaigns/{self.slug}/reservations", json={"email": email})
        self.assertEqual(response.status_code, 202, response.text)

    def outbox(self):
        return self.client.get("/api/dev/outbox").json()

    def latest_token(self, to=None):
        emails = [e for e in self.outbox() if to is None or e["to"] == to]
        return parse_qs(urlparse(emails[0]["link"]).query)["token"][0]

    def confirm(self, token):
        return self.client.post("/api/public/reservations/verify", json={"token": token})

    def count(self):
        return self.client.get(f"/api/public/campaigns/{self.slug}").json()["verified_count"]

    def connect(self):
        connection = open_database(self.database, SCHEMA)
        self.addCleanup(connection.close)
        return connection

    # Email capture

    def test_a_request_emails_a_verification_link_to_the_address_as_typed(self):
        self.reserve("Ana.Pop+fest@Example.com")
        [email] = self.outbox()
        self.assertEqual(email["to"], "Ana.Pop+fest@Example.com")
        self.assertIn("Confirm your free reservation for Open Air", email["subject"])
        self.assertTrue(email["link"].startswith("http://fans.test/verify?token="))
        self.assertIn(email["link"], email["body"])
        self.assertIn("will not be charged", email["body"])

    def test_the_dev_outbox_is_off_unless_emails_are_captured(self):
        settings = Settings(database=self.database, email_backend="smtp", smtp_host="smtp.test")
        client = self.enterContext(TestClient(create_app(settings, clock=self.clock)))
        self.assertEqual(client.get("/api/dev/outbox").status_code, 404)

    # Verification and counting

    def test_only_a_verified_email_counts(self):
        self.reserve("ana@example.com")
        self.assertEqual(self.count(), 0)
        response = self.confirm(self.latest_token())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"slug": self.slug, "already_confirmed": False,
                                           "message": "Your reservation is confirmed!"})
        self.assertEqual(self.count(), 1)

    def test_confirming_twice_counts_once(self):
        self.reserve("ana@example.com")
        token = self.latest_token()
        self.confirm(token)
        again = self.confirm(token)
        self.assertEqual((again.status_code, again.json()["already_confirmed"]), (200, True))
        self.assertEqual(self.count(), 1)

    def test_one_inbox_counts_once_whatever_the_spelling(self):
        for email in ("ana.pop@gmail.com", "AnaPop@gmail.com", "ana.pop+x@googlemail.com"):
            self.reserve(email)
            self.confirm(self.latest_token())
        self.assertEqual(self.count(), 1)

    def test_requesting_again_after_confirming_sends_nothing(self):
        self.reserve("ana@example.com")
        self.confirm(self.latest_token())
        self.reserve("ana@example.com")
        self.assertEqual(len(self.outbox()), 1)

    def test_a_new_request_replaces_the_previous_link(self):
        self.reserve("ana@example.com")
        old = self.latest_token()
        self.reserve("ana@example.com")
        new = self.latest_token()
        self.assertEqual(self.confirm(old).status_code, 404)
        self.assertEqual(self.confirm(new).status_code, 200)
        self.assertEqual(self.count(), 1)

    def test_unknown_and_expired_links_do_not_count(self):
        self.assertEqual(self.confirm("not-a-real-token-value").status_code, 404)
        self.reserve("ana@example.com")
        token = self.latest_token()
        self.clock.now = START + self.settings.verification_ttl
        response = self.confirm(token)
        self.assertEqual(response.status_code, 410)
        self.assertIn("expired", response.json()["detail"])
        self.assertEqual(self.count(), 0)

    # The cutoff

    def test_confirmations_at_or_after_the_deadline_do_not_count(self):
        self.reserve("ana@example.com")
        self.reserve("ion@example.com")
        self.confirm(self.latest_token("ana@example.com"))
        late = self.latest_token("ion@example.com")
        self.clock.now = DEADLINE
        response = self.confirm(late)
        self.assertEqual(response.status_code, 409)
        page = self.client.get(f"/api/public/campaigns/{self.slug}").json()
        self.assertEqual((page["status"], page["verified_count"]), ("unsuccessful", 1))

    def test_a_confirmation_cannot_land_after_the_campaign_was_finalized(self):
        self.reserve("ana@example.com")
        token = self.latest_token()
        db = self.connect()
        store.settle_due(db, now=DEADLINE)
        # A request that read the clock just before the deadline but reached the
        # database after finalization must not change the recorded outcome.
        with self.assertRaises(store.ClosedError):
            verification.verify(db, token, now=DEADLINE - timedelta(microseconds=1))
        page = self.client.get(f"/api/public/campaigns/{self.slug}").json()
        self.assertEqual((page["status"], page["verified_count"]), ("unsuccessful", 0))

    def test_the_demo_flow_confirms_a_campaign_that_meets_its_target(self):
        for email in ("ana@example.com", "ion@example.com"):
            self.reserve(email)
            self.confirm(self.latest_token(email))
        self.clock.now = DEADLINE
        first = self.client.get(f"/api/public/campaigns/{self.slug}").json()
        self.clock.now = DEADLINE + timedelta(days=3)
        retry = self.client.get(f"/api/public/campaigns/{self.slug}").json()
        self.assertEqual((first["status"], first["verified_count"]), ("confirmed", 2))
        self.assertEqual(retry, first)

    # Concurrency

    def test_concurrent_confirmations_of_one_link_count_once(self):
        self.reserve("ana@example.com")
        token = self.latest_token()
        barrier = Barrier(8)

        def confirm(_):
            db = self.connect()
            barrier.wait()
            return verification.verify(db, token, now=START + timedelta(minutes=1)).already

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(confirm, range(8)))
        self.assertEqual(sorted(results), [False] + [True] * 7)
        self.assertEqual(self.count(), 1)

    def test_concurrent_requests_for_one_inbox_create_one_reservation(self):
        campaign_id = self.client.get("/api/campaigns", headers=campaign_headers()).json()[0]["id"]
        barrier = Barrier(8)

        def request(index):
            db = self.connect()
            barrier.wait()
            return store.request_reservation(db, campaign_id, email="ana@example.com",
                                             contact_email=f"ana+{index}@example.com", now=START)

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(request, range(8)))
        self.assertEqual(len({reservation_id for reservation_id, _ in results}), 1)
        self.assertEqual(sum(created for _, created in results), 1)
        with closing(sqlite3.connect(self.database)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0], 1)


if __name__ == "__main__":
    unittest.main()
