"""Run the organizer and the reservations app on loopback with isolated demo data."""

import json
import os
import secrets
import socket
import subprocess
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

import uvicorn
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.db import open_database
from backend.app.deps import SCHEMA
from backend.app.main import create_app
from backend.app.reservations.store import find_by_slug, request_reservation
from backend.app.reservations.verification import issue_token, verify
from backend.app.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
START = datetime(2030, 6, 1, 12, tzinfo=timezone.utc)
DEADLINE = START + timedelta(days=7)


class DemoClock:
    now = START

    def __call__(self):
        return self.now


def fan_app(settings, assets, clock):
    app = create_app(settings, clock=clock)
    index = assets / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"Build the development fan frontend first. Missing {index}")

    @app.get("/dev/inbox")
    @app.get("/verify")
    @app.get("/c/{slug}")
    def fan_page():
        return FileResponse(index)

    app.mount("/", StaticFiles(directory=assets, html=True))
    return app


@contextmanager
def serve_fans(database, assets, clock, keys):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
        settings = Settings(database=database, public_url=origin, email_backend="capture", campaign_keys=keys)
        app = fan_app(settings, assets, clock)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            yield origin
        finally:
            server.should_exit = True
            thread.join(timeout=10)


@contextmanager
def organizer(fan_origin, accounts, keys):
    script = Path(__file__).with_name("organizer.mjs")
    command = ["node", str(script), START.isoformat()]
    env = dict(os.environ, HACKARTON_CAMPAIGN_API=fan_origin, HACKARTON_PUBLIC_URL=fan_origin,
               HACKARTON_ORGANIZERS=json.dumps(accounts), HACKARTON_CAMPAIGN_KEYS=json.dumps(keys))
    env.pop("HACKARTON_ORGANIZER_ORIGIN", None)
    with subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True) as process:
        try:
            origin = process.stdout.readline().strip()
            if not origin.startswith("http://127.0.0.1:"):
                raise RuntimeError("The organizer demo failed to start.")
            yield origin
        finally:
            process.terminate()


@contextmanager
def services():
    assets = ROOT / "frontend/dist/hackarton-web/browser"
    clock = DemoClock()
    accounts = {name: {"workspace": name, "password": secrets.token_urlsafe()} for name in ("summer", "winter")}
    keys = {workspace: secrets.token_urlsafe() for workspace in accounts}
    with TemporaryDirectory() as temp:
        database = Path(temp) / "reservations.db"
        with serve_fans(database, assets, clock, keys) as fans, organizer(fans, accounts, keys) as workspace:
            yield workspace, clock, database, accounts


def seed_verified(database, slug, count):
    with closing(open_database(database, SCHEMA)) as db:
        campaign = find_by_slug(db, slug, now=START)
        for index in range(count):
            email = f"seed-{index}@example.test"
            reservation, _ = request_reservation(db, campaign.id, email=email, contact_email=email, now=START)
            token = issue_token(db, reservation, now=START, ttl=timedelta(days=1))
            verify(db, token, now=START)
