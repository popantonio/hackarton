import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from app.db import to_db_time
from app.reservations import store as campaigns
from app.reservations.lifecycle import LifecycleError, Status
from app.reservations.store import CampaignStore, NotFoundError

from .helpers import DEADLINE, START, DatabaseTestCase, scenario


class CampaignStoreTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.store = CampaignStore(self.db, workspace_id="one")

    def create(self, target=3):
        return self.store.create_draft(scenario=scenario(), target=target, deadline=DEADLINE, now=START)

    def add_reservation(self, campaign, verified_at):
        email = f"{uuid.uuid4().hex}@example.com"
        self.db.execute(
            "INSERT INTO reservations (reservation_id, campaign_id, email, contact_email, requested_at, verified_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), campaign.id, email, email, to_db_time(START),
             to_db_time(verified_at) if verified_at else None),
        )

    def test_a_draft_is_stored_with_its_snapshot(self):
        draft = self.create()
        stored = self.store.get(draft.id, now=START)
        self.assertEqual(stored, draft)
        self.assertEqual(stored.status, Status.DRAFT)

    def test_other_workspaces_cannot_see_or_publish_a_campaign(self):
        draft = self.create()
        other = CampaignStore(self.db, workspace_id="two")
        with self.assertRaises(NotFoundError):
            other.get(draft.id, now=START)
        with self.assertRaises(NotFoundError):
            other.publish(draft.id, now=START)
        self.assertEqual(other.list(now=START), [])

    def test_only_published_campaigns_are_found_by_public_slug(self):
        draft = self.create()
        self.assertIsNone(campaigns.find_by_slug(self.db, "anything", now=START))
        published = self.store.publish(draft.id, now=START)
        self.assertEqual(campaigns.find_by_slug(self.db, published.public_slug, now=START), published)
        self.assertEqual(self.store.publish(draft.id, now=START + timedelta(hours=1)), published)

    def test_publishing_after_the_deadline_is_rejected_and_nothing_changes(self):
        draft = self.create()
        with self.assertRaises(LifecycleError):
            self.store.publish(draft.id, now=DEADLINE)
        self.assertEqual(self.store.get(draft.id, now=DEADLINE).status, Status.DRAFT)

    def test_outcome_counts_only_reservations_verified_before_the_deadline(self):
        campaign = self.store.publish(self.create(target=3).id, now=START)
        self.add_reservation(campaign, START + timedelta(days=1))
        self.add_reservation(campaign, DEADLINE - timedelta(microseconds=1))
        self.add_reservation(campaign, DEADLINE)  # at the cutoff: does not count
        self.add_reservation(campaign, None)  # never verified: does not count
        final = self.store.get(campaign.id, now=DEADLINE)
        self.assertEqual((final.status, final.verified_count), (Status.UNSUCCESSFUL, 2))

    def test_the_outcome_is_stored_once_and_stable_on_retry(self):
        campaign = self.store.publish(self.create(target=1).id, now=START)
        self.add_reservation(campaign, START + timedelta(hours=1))
        self.assertEqual(self.store.get(campaign.id, now=DEADLINE - timedelta(seconds=1)).status, Status.PUBLISHED)
        final = self.store.get(campaign.id, now=DEADLINE)
        self.assertEqual(final.status, Status.CONFIRMED)
        self.add_reservation(campaign, START + timedelta(hours=2))
        later = self.store.get(campaign.id, now=DEADLINE + timedelta(days=1))
        self.assertEqual(later, final)

    def test_concurrent_finalizers_agree_on_one_outcome(self):
        campaign = self.store.publish(self.create(target=2).id, now=START)
        self.add_reservation(campaign, START + timedelta(hours=1))
        self.add_reservation(campaign, START + timedelta(hours=2))
        barrier = Barrier(8)

        def finalize(offset):
            connection = self.connect()
            barrier.wait()
            return campaigns.settle(connection, campaign, now=DEADLINE + timedelta(seconds=offset))

        with ThreadPoolExecutor(8) as pool:
            results = list(pool.map(finalize, range(8)))
        self.assertEqual({(r.status, r.verified_count, r.finalized_at) for r in results},
                         {(Status.CONFIRMED, 2, results[0].finalized_at)})
        self.assertEqual(self.store.get(campaign.id, now=DEADLINE + timedelta(days=1)), results[0])

    def test_settle_due_finalizes_every_campaign_past_its_deadline(self):
        due = self.store.publish(self.create().id, now=START)
        later = self.store.create_draft(scenario=scenario(), target=1, deadline=DEADLINE + timedelta(days=1), now=START)
        later = self.store.publish(later.id, now=START)
        settled = campaigns.settle_due(self.db, now=DEADLINE)
        self.assertEqual([c.id for c in settled], [due.id])
        self.assertEqual(self.store.get(later.id, now=DEADLINE).status, Status.PUBLISHED)


if __name__ == "__main__":
    unittest.main()
