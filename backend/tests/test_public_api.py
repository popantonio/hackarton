import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.db import to_db_time
from app.main import create_app
from app.settings import RateLimit, Settings

from .helpers import CAMPAIGN_KEYS, DEADLINE, START, FixedClock, campaign_headers

PUBLIC_FIELDS = {
    "slug", "status", "headliner", "concept", "price_eur", "target",
    "verified_count", "deadline", "accepting_reservations",
}


class PublicCampaignTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(temp) / "api.db"
        self.clock = FixedClock()
        # Generous resend limit: these tests repeat requests on purpose.
        settings = Settings(database=self.database, campaign_keys=CAMPAIGN_KEYS,
                            emails_per_address=RateLimit(100, timedelta(hours=1)))
        app = create_app(settings, clock=self.clock)
        self.client = self.enterContext(TestClient(app))

    def create_draft(self, target=2):
        body = {
            "run_id": "fixture-v1",
            "scenario": {"headliner": "The Night Ferries", "concept": "Open Air", "price_eur": 35},
            "target": target,
            "deadline": DEADLINE.isoformat(),
        }
        return self.client.post("/api/campaigns", json=body, headers=campaign_headers()).json()

    def publish(self, campaign_id):
        return self.client.post(f"/api/campaigns/{campaign_id}/publish", headers=campaign_headers())

    def published_slug(self, target=2):
        return self.publish(self.create_draft(target)["id"]).json()["public_slug"]

    def reserve(self, slug, email):
        return self.client.post(f"/api/public/campaigns/{slug}/reservations", json={"email": email})

    def verify_directly(self, slug, when):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute(
                "UPDATE reservations SET verified_at = ? WHERE verified_at IS NULL AND campaign_id = "
                "(SELECT campaign_id FROM campaigns WHERE public_slug = ?)",
                (to_db_time(when), slug),
            )

    def reservation_count(self):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]

    # Publishing

    def test_only_explicit_publication_creates_a_public_link(self):
        draft = self.create_draft()
        self.assertIsNone(draft["public_slug"])
        response = self.publish(draft["id"])
        self.assertEqual(response.status_code, 200)
        campaign = response.json()
        self.assertEqual(campaign["status"], "published")
        self.assertTrue(campaign["public_slug"])
        self.assertEqual(self.publish(draft["id"]).json(), campaign)

    def test_other_workspaces_cannot_publish(self):
        draft = self.create_draft()
        path = f"/api/campaigns/{draft['id']}"
        self.assertEqual(self.client.post(path + "/publish", headers=campaign_headers("other")).status_code, 404)
        self.assertEqual(self.client.get(path, headers=campaign_headers()).json()["status"], "draft")

    def test_a_draft_past_its_deadline_cannot_be_published(self):
        draft = self.create_draft()
        self.clock.now = DEADLINE
        response = self.publish(draft["id"])
        self.assertEqual(response.status_code, 409)
        self.assertIn("deadline has passed", response.json()["detail"])

    # Public page

    def test_the_public_page_shows_the_offer_and_progress_only(self):
        slug = self.published_slug(target=2)
        page = self.client.get(f"/api/public/campaigns/{slug}").json()
        self.assertEqual(set(page), PUBLIC_FIELDS)
        self.assertEqual(page | {"deadline": None}, {
            "slug": slug, "status": "published", "headliner": "The Night Ferries", "concept": "Open Air",
            "price_eur": 35.0, "target": 2, "verified_count": 0, "deadline": None, "accepting_reservations": True,
        })
        self.assertEqual(page["deadline"], "2026-12-19T10:00:00Z")

    def test_unknown_slugs_are_not_found(self):
        self.create_draft()
        self.assertEqual(self.client.get("/api/public/campaigns/not-a-campaign").status_code, 404)
        self.assertEqual(self.reserve("not-a-campaign", "ana@example.com").status_code, 404)

    def test_progress_counts_verified_reservations_and_the_outcome_shows_after_the_deadline(self):
        slug = self.published_slug(target=2)
        self.reserve(slug, "ana@example.com")
        self.reserve(slug, "ion@example.com")
        self.verify_directly(slug, START + timedelta(hours=1))
        self.assertEqual(self.client.get(f"/api/public/campaigns/{slug}").json()["verified_count"], 2)

        self.clock.now = DEADLINE
        page = self.client.get(f"/api/public/campaigns/{slug}").json()
        self.assertEqual((page["status"], page["verified_count"], page["accepting_reservations"]),
                         ("confirmed", 2, False))

    # Reservation requests

    def test_fans_can_request_a_reservation_while_the_campaign_is_open(self):
        slug = self.published_slug()
        response = self.reserve(slug, "Ana@Example.com")
        self.assertEqual(response.status_code, 202)
        self.assertIn("confirm", response.json()["message"])
        self.assertEqual(self.reservation_count(), 1)

    def test_repeated_requests_for_one_inbox_create_one_reservation_and_look_the_same(self):
        slug = self.published_slug()
        first = self.reserve(slug, "ana.pop@gmail.com")
        for email in ("ANA.POP@gmail.com", "anapop+again@gmail.com", "a.n.a.p.o.p@googlemail.com"):
            with self.subTest(email=email):
                again = self.reserve(slug, email)
                self.assertEqual((again.status_code, again.json()), (first.status_code, first.json()))
        self.assertEqual(self.reservation_count(), 1)

    def test_invalid_emails_are_rejected(self):
        slug = self.published_slug()
        self.assertEqual(self.reserve(slug, "not-an-email").status_code, 422)
        self.assertEqual(self.reservation_count(), 0)

    def test_requests_at_or_after_the_deadline_are_refused(self):
        slug = self.published_slug()
        self.clock.now = DEADLINE
        response = self.reserve(slug, "ana@example.com")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.reservation_count(), 0)


if __name__ == "__main__":
    unittest.main()
