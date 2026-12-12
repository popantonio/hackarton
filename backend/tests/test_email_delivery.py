import socket
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from fastapi.testclient import TestClient

from app.deps import get_mailer
from app.mail import DeliveryError, Email, SmtpConfig, SmtpMailer
from app.main import create_app
from app.settings import RateLimit, Settings, SettingsError

from .fake_smtp import FakeSmtpServer
from .helpers import CAMPAIGN_KEYS, DEADLINE, START, FixedClock, campaign_headers


class FailingMailer:
    def send(self, email, *, now):
        raise DeliveryError("provider unavailable")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class ApiTestCase(unittest.TestCase):
    settings_overrides: dict = {}

    def setUp(self):
        temp = self.enterContext(tempfile.TemporaryDirectory())
        self.clock = FixedClock()
        self.settings = Settings(database=Path(temp) / "api.db", public_url="http://fans.test",
                                 campaign_keys=CAMPAIGN_KEYS, **self.settings_overrides)
        self.app = create_app(self.settings, clock=self.clock)
        self.client = self.enterContext(TestClient(self.app))
        body = {"run_id": "fixture-v1", "scenario": {"concept": "Open Air", "price_eur": 35}, "target": 1,
                "deadline": DEADLINE.isoformat()}
        draft = self.client.post("/api/campaigns", json=body, headers=campaign_headers()).json()
        self.slug = self.client.post(f"/api/campaigns/{draft['id']}/publish", headers=campaign_headers()).json()["public_slug"]

    def reserve(self, email="ana@example.com"):
        return self.client.post(f"/api/public/campaigns/{self.slug}/reservations", json={"email": email})

    def confirm(self, token):
        return self.client.post("/api/public/reservations/verify", json={"token": token})

    def count(self):
        return self.client.get(f"/api/public/campaigns/{self.slug}").json()["verified_count"]

    def emails(self):
        return self.client.get("/api/dev/outbox").json()


class DeliveryFailureTests(ApiTestCase):
    def test_a_failed_delivery_is_reported_and_never_counts(self):
        self.app.dependency_overrides[get_mailer] = lambda: FailingMailer()
        response = self.reserve()
        self.assertEqual(response.status_code, 503)
        self.assertIn("couldn't send", response.json()["detail"])
        self.assertEqual(self.count(), 0)

    def test_the_fan_can_retry_after_a_failed_delivery(self):
        self.app.dependency_overrides[get_mailer] = lambda: FailingMailer()
        self.reserve()
        del self.app.dependency_overrides[get_mailer]
        self.assertEqual(self.reserve().status_code, 202)
        [email] = self.emails()
        token = parse_qs(urlparse(email["link"]).query)["token"][0]
        self.assertEqual(self.confirm(token).status_code, 200)
        self.assertEqual(self.count(), 1)


class RequestRateLimitTests(ApiTestCase):
    settings_overrides = {
        "requests_per_ip": RateLimit(3, timedelta(minutes=10)),
        "emails_per_address": RateLimit(2, timedelta(hours=1)),
    }

    def test_resends_to_one_inbox_are_limited(self):
        self.assertEqual([self.reserve("ana@example.com").status_code for _ in range(2)], [202, 202])
        refused = self.reserve("Ana@Example.com")
        self.assertEqual(refused.status_code, 429)
        self.assertEqual(len(self.emails()), 2)
        self.clock.now = START + timedelta(hours=1, seconds=1)
        self.assertEqual(self.reserve("ana@example.com").status_code, 202)

    def test_requests_from_one_address_are_limited(self):
        statuses = [self.reserve(f"fan{i}@example.com").status_code for i in range(4)]
        self.assertEqual(statuses, [202, 202, 202, 429])
        self.assertEqual(len(self.emails()), 3)
        self.clock.now = START + timedelta(minutes=10, seconds=1)
        self.assertEqual(self.reserve("fan9@example.com").status_code, 202)


class VerifyRateLimitTests(ApiTestCase):
    settings_overrides = {"verifications_per_ip": RateLimit(2, timedelta(minutes=10))}

    def test_confirmation_attempts_from_one_address_are_limited(self):
        statuses = [self.confirm(f"guess-{i}-0123456789").status_code for i in range(3)]
        self.assertEqual(statuses, [404, 404, 429])


class SmtpMailerTests(unittest.TestCase):
    def config(self, port):
        return SmtpConfig(host="127.0.0.1", port=port, username=None, password=None,
                          sender='"AI, Please!" <no-reply@ai-please.test>', security="none")

    def test_sends_the_verification_email(self):
        with FakeSmtpServer() as server:
            email = Email(to="ana+fest@example.com", subject="Confirm your free reservation",
                          body="Confirm here:\nhttp://fans.test/verify?token=abc\n")
            SmtpMailer(self.config(server.port)).send(email, now=START)
        [(recipients, message)] = server.messages
        self.assertEqual(recipients, ["ana+fest@example.com"])
        self.assertEqual(message["To"], "ana+fest@example.com")
        self.assertEqual(message["From"], '"AI, Please!" <no-reply@ai-please.test>')
        self.assertEqual(message["Subject"], "Confirm your free reservation")
        self.assertIn("http://fans.test/verify?token=abc", message.get_payload(decode=True).decode())

    def test_a_refused_recipient_raises_a_delivery_error(self):
        with FakeSmtpServer() as server:
            server.reject_recipients = True
            with self.assertRaises(DeliveryError):
                SmtpMailer(self.config(server.port)).send(Email(to="ana@example.com", subject="s", body="b"), now=START)

    def test_an_unreachable_provider_raises_a_delivery_error(self):
        mailer = SmtpMailer(replace(self.config(free_port()), timeout=2))
        with self.assertRaises(DeliveryError):
            mailer.send(Email(to="ana@example.com", subject="s", body="b"), now=START)

    def test_the_api_delivers_through_smtp_when_configured(self):
        with FakeSmtpServer() as server, tempfile.TemporaryDirectory() as temp:
            settings = Settings(database=Path(temp) / "api.db", email_backend="smtp", smtp_host="127.0.0.1",
                                smtp_port=server.port, smtp_security="none", public_url="http://fans.test",
                                campaign_keys=CAMPAIGN_KEYS)
            with TestClient(create_app(settings, clock=FixedClock())) as client:
                body = {"run_id": "fixture-v1", "scenario": {"concept": "Open Air", "price_eur": 35}, "target": 1,
                        "deadline": DEADLINE.isoformat()}
                draft = client.post("/api/campaigns", json=body, headers=campaign_headers()).json()
                slug = client.post(f"/api/campaigns/{draft['id']}/publish", headers=campaign_headers()).json()["public_slug"]
                response = client.post(f"/api/public/campaigns/{slug}/reservations", json={"email": "ana@example.com"})
                self.assertEqual(response.status_code, 202)
                self.assertEqual(client.get("/api/dev/outbox").status_code, 404)
        [(recipients, message)] = server.messages
        self.assertEqual(recipients, ["ana@example.com"])
        self.assertIn("http://fans.test/verify?token=", message.get_payload(decode=True).decode())


class SettingsTests(unittest.TestCase):
    def test_smtp_needs_a_host(self):
        with self.assertRaisesRegex(SettingsError, "SMTP_HOST"):
            create_app(Settings(email_backend="smtp"))

    def test_unknown_email_backends_are_rejected(self):
        with self.assertRaises(SettingsError):
            create_app(Settings(email_backend="carrier-pigeon"))


if __name__ == "__main__":
    unittest.main()
