"""Create and publish a demo campaign, then print its public link.

Run from backend/:  python -m app.reservations.demo [--days 7] [--target 25]
"""

from __future__ import annotations

import argparse
from datetime import timedelta
from decimal import Decimal

from ..db import open_database
from ..deps import utc_now
from ..settings import Settings
from .lifecycle import Scenario
from .store import SCHEMA, CampaignStore


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=float, default=7, help="days until the deadline (default 7)")
    parser.add_argument("--target", type=int, default=25, help="verified reservations needed (default 25)")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    now = utc_now()
    connection = open_database(settings.database, SCHEMA)
    try:
        campaigns = CampaignStore(connection, workspace_id=settings.workspace_id)
        draft = campaigns.create_draft(
            scenario=Scenario(run_id="demo-open-air-35", headliner="The Night Ferries", concept="Open Air Sessions",
                              price_eur=Decimal("35")),
            target=args.target,
            deadline=now + timedelta(days=args.days),
            now=now,
        )
        campaign = campaigns.publish(draft.id, now=now)
    finally:
        connection.close()
    print(f"Published campaign {campaign.id}")
    print(f"Public page: {settings.public_url}/c/{campaign.public_slug}")


if __name__ == "__main__":
    main()
