"""Start the organizer, fan pages and captured-email inbox for a local presentation."""

import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from demo.e2e.services import ROOT, DemoClock, organizer, serve_fans


def present():
    assets = ROOT / "frontend/dist/hackarton-web/browser"
    password = secrets.token_urlsafe(8)
    accounts = {"demo": {"workspace": "festival", "password": password}}
    keys = {"festival": secrets.token_urlsafe(32)}
    with TemporaryDirectory() as directory:
        database = Path(directory) / "reservations.db"
        with serve_fans(database, assets, DemoClock(), keys) as fans:
            with organizer(fans, accounts, keys) as workspace:
                print(f"Organizer: {workspace}/upload\nSign in: demo / {password}", flush=True)
                print(f"Captured email: {fans}/dev/inbox", flush=True)
                print("Press Ctrl+C to stop. Each start creates a fresh demo.", flush=True)
                while True:
                    sleep(3600)


if __name__ == "__main__":
    try:
        present()
    except KeyboardInterrupt:
        pass
