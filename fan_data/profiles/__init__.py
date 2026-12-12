"""Load festival profiles: one JSON file per festival edition, every fact with its source."""

import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

PROFILE_DIR = Path(__file__).resolve().parent
CURRENCIES = ("EUR", "RON")
_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_VIDEO = re.compile(r"[A-Za-z0-9_-]{11}")
_CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")


class ProfileError(ValueError):
    """A profile file is missing, malformed or has a fact without a source."""


def _fail(profile_id: str, message: str):
    raise ProfileError(f"{profile_id}: {message}")


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _source(pid: str, where: str, item: dict) -> None:
    url = item.get("source")
    if not (isinstance(url, str) and url.startswith("https://") and " " not in url):
        _fail(pid, f"{where} needs an https source link.")


def _amount(pid: str, where: str, value) -> None:
    if type(value) not in (int, float) or not value > 0:
        _fail(pid, f"{where} must be a positive number.")


def validate(data: dict, expected_id: str | None = None) -> dict:
    """Return the profile unchanged, or raise ProfileError naming the first problem."""
    if not isinstance(data, dict):
        raise ProfileError("A profile must be a JSON object.")
    pid = data.get("id")
    if not (isinstance(pid, str) and _ID.fullmatch(pid)):
        raise ProfileError("A profile needs a lowercase id such as beach-please-2026.")
    if expected_id is not None and pid != expected_id:
        _fail(pid, f"the id must match the file name {expected_id}.json.")
    for field in ("name", "location"):
        if not _text(data.get(field)):
            _fail(pid, f"{field} is required.")
    if data.get("currency") not in CURRENCIES:
        _fail(pid, f"currency must be one of {', '.join(CURRENCIES)}.")

    dates = data.get("dates")
    if not isinstance(dates, dict):
        _fail(pid, "dates are required.")
    try:
        start, end = date.fromisoformat(dates["start"]), date.fromisoformat(dates["end"])
    except (KeyError, TypeError, ValueError):
        _fail(pid, "dates need ISO start and end days.")
    if end < start:
        _fail(pid, "the end date is before the start date.")
    _source(pid, "dates", dates)

    rate = data.get("ron_per_eur")
    if not isinstance(rate, dict):
        _fail(pid, "ron_per_eur is required.")
    _amount(pid, "ron_per_eur", rate.get("value"))
    _source(pid, "ron_per_eur", rate)

    lists = {"genres": "name", "artists": "name", "price_tiers": "name"}
    for field, key in lists.items():
        items = data.get(field)
        if not isinstance(items, list):
            _fail(pid, f"{field} must be a list. Leave it empty when unknown.")
        seen = set()
        for number, item in enumerate(items, 1):
            where = f"{field} item {number}"
            if not isinstance(item, dict) or not _text(item.get(key)):
                _fail(pid, f"{where} needs a {key}.")
            if item[key].casefold() in seen:
                _fail(pid, f"{where} repeats {item[key]}.")
            seen.add(item[key].casefold())
            _source(pid, where, item)
    for number, tier in enumerate(data["price_tiers"], 1):
        where = f"price_tiers item {number}"
        _amount(pid, where, tier.get("price"))
        if tier.get("currency") not in CURRENCIES:
            _fail(pid, f"{where} needs a currency of {', '.join(CURRENCIES)}.")
        if type(tier.get("days")) is not int or tier["days"] < 1:
            _fail(pid, f"{where} needs the number of days it covers.")
    for number, artist in enumerate(data["artists"], 1):
        aliases = artist.get("aliases", [])
        if not isinstance(aliases, list) or not all(_text(alias) for alias in aliases):
            _fail(pid, f"artists item {number} has invalid aliases.")

    youtube = data.get("youtube")
    if not isinstance(youtube, dict):
        _fail(pid, "youtube is required. Use empty lists when unknown.")
    for field, pattern in (("channel_ids", _CHANNEL), ("video_ids", _VIDEO)):
        items = youtube.get(field)
        if not isinstance(items, list):
            _fail(pid, f"youtube.{field} must be a list.")
        for number, item in enumerate(items, 1):
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not pattern.fullmatch(item["id"]):
                _fail(pid, f"youtube.{field} item {number} has an invalid id.")
            if not _text(item.get("title")):
                _fail(pid, f"youtube.{field} item {number} needs a title.")
    return data


def profile_ids(directory: Path = PROFILE_DIR) -> list[str]:
    return sorted(path.stem for path in directory.glob("*.json"))


def load_profile(profile_id: str, directory: Path = PROFILE_DIR) -> dict:
    if not (isinstance(profile_id, str) and _ID.fullmatch(profile_id)):
        raise ProfileError("Use a profile id such as beach-please-2026.")
    path = directory / f"{profile_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ProfileError(f"{profile_id}: no such festival profile.") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ProfileError(f"{profile_id}: the file is not valid JSON ({error}).") from None
    return validate(data, profile_id)


def load_profiles(directory: Path = PROFILE_DIR) -> list[dict]:
    return [load_profile(pid, directory) for pid in profile_ids(directory)]


def to_eur(amount: int | float, currency: str, profile: dict) -> float:
    """Convert a price to EUR with the profile's fixed rate, rounded to cents."""
    if currency == "EUR":
        value = Decimal(str(amount))
    elif currency == "RON":
        value = Decimal(str(amount)) / Decimal(str(profile["ron_per_eur"]["value"]))
    else:
        raise ProfileError(f"Unsupported currency {currency}.")
    return float(value.quantize(Decimal("0.01")))
