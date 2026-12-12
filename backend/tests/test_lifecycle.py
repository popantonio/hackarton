import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta
from decimal import Decimal

from app.reservations import lifecycle
from app.reservations.lifecycle import LifecycleError, Status

from .helpers import DEADLINE, START, scenario


def draft(**overrides):
    values = {
        "campaign_id": "c1", "workspace_id": "w1", "scenario": scenario(),
        "target": 100, "deadline": DEADLINE, "now": START,
    }
    return lifecycle.new_draft(**(values | overrides))


def published():
    return lifecycle.publish(draft(), now=START, slug="public-slug")


class DraftTests(unittest.TestCase):
    def test_draft_snapshots_scenario_price_target_and_deadline(self):
        campaign = draft()
        self.assertEqual(campaign.status, Status.DRAFT)
        self.assertEqual(campaign.scenario.concept, "After Hours")
        self.assertEqual(campaign.price_eur, Decimal("48"))
        self.assertEqual(campaign.target, 100)
        self.assertEqual(campaign.deadline, DEADLINE)
        self.assertIsNone(campaign.public_slug)
        with self.assertRaises(FrozenInstanceError):
            campaign.target = 1

    def test_scenario_needs_headliner_or_concept(self):
        with self.assertRaisesRegex(LifecycleError, "headliner"):
            draft(scenario=scenario(headliner=" ", concept=None))
        self.assertEqual(draft(scenario=scenario(headliner="Duo", concept=None)).scenario.headliner, "Duo")

    def test_price_must_be_positive_with_at_most_two_decimals(self):
        for price in ("0", "-5", "10.005"):
            with self.subTest(price=price), self.assertRaises(LifecycleError):
                draft(scenario=scenario(price_eur=Decimal(price)))
        self.assertEqual(draft(scenario=scenario(price_eur=Decimal("19.99"))).price_eur, Decimal("19.99"))

    def test_target_must_be_a_positive_whole_number(self):
        for target in (0, -1, 2.5, True):
            with self.subTest(target=target), self.assertRaises(LifecycleError):
                draft(target=target)

    def test_deadline_must_be_in_the_future_and_timezone_aware(self):
        with self.assertRaises(LifecycleError):
            draft(deadline=START)
        with self.assertRaisesRegex(LifecycleError, "timezone"):
            draft(deadline=datetime(2027, 1, 1, 18, 0))


class PublishTests(unittest.TestCase):
    def test_publish_makes_a_draft_public_with_a_slug(self):
        campaign = lifecycle.publish(draft(), now=START + timedelta(hours=1))
        self.assertEqual(campaign.status, Status.PUBLISHED)
        self.assertEqual(campaign.published_at, START + timedelta(hours=1))
        self.assertTrue(campaign.public_slug)

    def test_publishing_twice_changes_nothing(self):
        campaign = published()
        self.assertIs(lifecycle.publish(campaign, now=START + timedelta(days=1)), campaign)

    def test_a_draft_cannot_be_published_after_its_deadline(self):
        with self.assertRaisesRegex(LifecycleError, "deadline has passed"):
            lifecycle.publish(draft(), now=DEADLINE)

    def test_a_finished_campaign_cannot_be_published_again(self):
        final = lifecycle.finalize(published(), verified_count=0, now=DEADLINE)
        with self.assertRaises(LifecycleError):
            lifecycle.publish(final, now=DEADLINE)


class ReservationWindowTests(unittest.TestCase):
    def test_only_published_campaigns_accept_reservations_before_the_deadline(self):
        self.assertFalse(lifecycle.accepts_reservations(draft(), now=START))
        campaign = published()
        self.assertTrue(lifecycle.accepts_reservations(campaign, now=DEADLINE - timedelta(microseconds=1)))
        self.assertFalse(lifecycle.accepts_reservations(campaign, now=DEADLINE))
        final = lifecycle.finalize(campaign, verified_count=100, now=DEADLINE)
        self.assertFalse(lifecycle.accepts_reservations(final, now=START))


class FinalizeTests(unittest.TestCase):
    def test_meeting_the_target_confirms_the_campaign(self):
        final = lifecycle.finalize(published(), verified_count=100, now=DEADLINE)
        self.assertEqual(final.status, Status.CONFIRMED)
        self.assertEqual((final.verified_count, final.finalized_at), (100, DEADLINE))

    def test_missing_the_target_makes_the_campaign_unsuccessful(self):
        final = lifecycle.finalize(published(), verified_count=99, now=DEADLINE)
        self.assertEqual(final.status, Status.UNSUCCESSFUL)

    def test_the_outcome_is_stable_on_retry(self):
        final = lifecycle.finalize(published(), verified_count=99, now=DEADLINE)
        retried = lifecycle.finalize(final, verified_count=500, now=DEADLINE + timedelta(hours=1))
        self.assertIs(retried, final)

    def test_no_outcome_before_the_deadline_or_for_drafts(self):
        with self.assertRaisesRegex(LifecycleError, "not been reached"):
            lifecycle.finalize(published(), verified_count=100, now=DEADLINE - timedelta(seconds=1))
        with self.assertRaises(LifecycleError):
            lifecycle.finalize(draft(), verified_count=100, now=DEADLINE)


if __name__ == "__main__":
    unittest.main()
