"""Collection dates travel with the CSV and its stored messages."""

from datetime import datetime, timedelta, timezone

RETENTION = timedelta(days=30)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def freshness_error(stamp: str, now: datetime) -> str | None:
    try:
        collected = datetime.fromisoformat(stamp)
    except ValueError:
        return "Invalid collection date. Collect the profile again."
    if collected.tzinfo is None or collected > now:
        return "A collection date must include a time zone and cannot be in the future."
    if now - collected >= RETENTION:
        return f"Collection expired after {RETENTION.days} days. Collect the profile again."
    return None
