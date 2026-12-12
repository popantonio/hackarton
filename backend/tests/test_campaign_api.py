import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.reservations.contract import CampaignView
from app.settings import Settings

from .helpers import DEADLINE, START, FixedClock

FIXTURES = Path(__file__).resolve().parent.parent / "app" / "reservations" / "fixtures" / "campaigns.json"


def draft_body(**overrides):
    body = {
        "run_id": "fixture-v1",
        "scenario": {"concept": "After Hours", "price_eur": 48},
        "target": 120,
        "deadline": DEADLINE.isoformat(),
    }
    return body | overrides


class CampaignApiTests(unittest.TestCase):
    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.database = Path(temp) / "api.db"
        self.clock = FixedClock()
        self.client = self.client_for("demo")

    def client_for(self, workspace):
        app = create_app(Settings(database=self.database, workspace_id=workspace), clock=self.clock)
        return self.enterContext(TestClient(app))

    def test_approving_a_scenario_creates_a_private_draft(self):
        response = self.client.post("/api/campaigns", json=draft_body())
        self.assertEqual(response.status_code, 201)
        campaign = response.json()
        self.assertEqual(campaign["status"], "draft")
        self.assertEqual(campaign["run_id"], "fixture-v1")
        self.assertEqual(campaign["scenario"], {"headliner": None, "concept": "After Hours", "price_eur": 48.0})
        self.assertEqual((campaign["price_eur"], campaign["target"]), (48.0, 120))
        self.assertEqual(campaign["deadline"], "2026-12-19T10:00:00Z")
        self.assertIsNone(campaign["public_slug"])
        self.assertIsNone(campaign["outcome"])
        self.assertEqual(self.client.get(f"/api/campaigns/{campaign['id']}").json(), campaign)
        self.assertEqual(self.client.get("/api/campaigns").json(), [campaign])

    def test_invalid_drafts_are_rejected_with_a_reason(self):
        cases = {
            "no run_id": {k: v for k, v in draft_body().items() if k != "run_id"},
            "no headliner or concept": draft_body(scenario={"price_eur": 48}),
            "zero price": draft_body(scenario={"concept": "X", "price_eur": 0}),
            "three decimals": draft_body(scenario={"concept": "X", "price_eur": 10.005}),
            "zero target": draft_body(target=0),
            "deadline without timezone": draft_body(deadline="2027-01-01T18:00:00"),
            "past deadline": draft_body(deadline=(START - timedelta(days=1)).isoformat()),
        }
        for name, body in cases.items():
            with self.subTest(name):
                response = self.client.post("/api/campaigns", json=body)
                self.assertEqual(response.status_code, 422, response.text)

    def test_campaigns_from_other_workspaces_are_not_found(self):
        campaign_id = self.client.post("/api/campaigns", json=draft_body()).json()["id"]
        other = self.client_for("other")
        self.assertEqual(other.get(f"/api/campaigns/{campaign_id}").status_code, 404)
        self.assertEqual(other.get("/api/campaigns").json(), [])
        self.assertEqual(self.client.get("/api/campaigns/missing").status_code, 404)


class FixtureTests(unittest.TestCase):
    def test_fixtures_follow_the_contract_and_lifecycle_rules(self):
        fixtures = json.loads(FIXTURES.read_text(encoding="utf-8"))
        self.assertEqual(set(fixtures), {"draft", "published", "confirmed", "unsuccessful"})
        for state, data in fixtures.items():
            with self.subTest(state):
                campaign = CampaignView.model_validate(data)
                self.assertEqual(campaign.status, state)
                self.assertEqual(campaign.price_eur, campaign.scenario.price_eur)
                self.assertEqual(campaign.public_slug is None, state == "draft")
                self.assertEqual(campaign.outcome is None, state in ("draft", "published"))
                if campaign.outcome:
                    met = campaign.outcome.verified_count >= campaign.target
                    self.assertEqual(met, state == "confirmed")
                    self.assertGreaterEqual(campaign.outcome.finalized_at, campaign.deadline)


if __name__ == "__main__":
    unittest.main()
