"""Collect a festival profile's public, top-level YouTube comments as a UTF-8 CSV."""

import argparse
import csv
import hmac
import json
import os
import re
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import retention
from .importer import Message, clean_text, parse_timestamp
from .profiles import ProfileError, load_profile

ENDPOINT = "https://www.googleapis.com/youtube/v3/commentThreads"
DATA_DIR = Path(__file__).resolve().parents[1] / "backend" / "data" / "youtube"
FIELDS = "nextPageToken,items(snippet/topLevelComment(id,snippet(authorChannelId/value,authorDisplayName,textDisplay,publishedAt)))"
CHANNEL_ID = re.compile(r"\bUC[A-Za-z0-9_-]{22}(?![A-Za-z0-9_-])")
ERROR_REASONS = {
    "commentsDisabled": "Comments are disabled for a configured YouTube source.",
    "quotaExceeded": "YouTube API quota exhausted. Retry after the quota resets.",
    "dailyLimitExceeded": "YouTube API daily quota exhausted. Retry after the quota resets.",
    "keyInvalid": "YouTube rejected YOUTUBE_API_KEY.",
}


class CollectionError(ValueError):
    """A safe diagnostic that may be shown to the operator."""


def _api_error(error: HTTPError) -> CollectionError:
    try:
        details = json.load(error)["error"]["errors"]
        for item in details:
            if item.get("reason") in ERROR_REASONS:
                return CollectionError(ERROR_REASONS[item["reason"]])
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return CollectionError(f"YouTube returned HTTP {error.code}. Check API access and the profile.")


class CommentThreads:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.quota_units = 0

    def _page(self, params: dict) -> dict:
        request = Request(f"{ENDPOINT}?{urlencode(params)}", headers={"X-Goog-Api-Key": self.api_key})
        self.quota_units += 1
        try:
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            with error:
                raise _api_error(error) from None
        except (URLError, TimeoutError, ConnectionError):
            raise CollectionError("Could not reach the YouTube Data API.") from None
        except ValueError:
            raise CollectionError("YouTube returned unreadable JSON.") from None

    def comments(self, source: dict):
        params = dict(source, part="snippet", textFormat="plainText", maxResults=100, fields=FIELDS)
        seen_tokens = set()
        while True:
            page = self._page(params)
            for item in page.get("items", []):
                yield item["snippet"]["topLevelComment"]
            token = page.get("nextPageToken")
            if not token:
                return
            if token in seen_tokens:
                raise CollectionError("YouTube returned a repeated page token.")
            seen_tokens.add(token)
            params["pageToken"] = token


def _sources(profile: dict):
    youtube = profile["youtube"]
    for field, query in (("video_ids", "videoId"), ("channel_ids", "allThreadsRelatedToChannelId")):
        for identifier in dict.fromkeys(entry["id"] for entry in youtube[field]):
            yield {query: identifier}


def _comment_text(snippet: dict) -> str:
    text = clean_text(snippet["textDisplay"], id_patterns=(CHANNEL_ID,))
    name = clean_text(snippet.get("authorDisplayName", ""))
    if name:
        pattern = r"(?<!\w)" + re.escape(name) + r"(?!\w)"
        return clean_text(re.sub(pattern, " ", text, flags=re.IGNORECASE))
    return text


def _message(snippet: dict, salt: bytes) -> Message | None:
    author = snippet.get("authorChannelId", {}).get("value")
    if not author:
        return None
    text = _comment_text(snippet)
    if not text:
        return None
    digest = hmac.digest(salt, author.encode("utf-8"), "sha256").hex()
    return Message("comment", text, parse_timestamp(snippet.get("publishedAt", "")), digest)


def _messages(api: CommentThreads, sources: list, salt: bytes):
    seen_ids = set()
    for source in sources:
        for comment in api.comments(source):
            identifier = comment["id"]
            if identifier in seen_ids:
                continue
            message = _message(comment["snippet"], salt)
            if message is not None:
                seen_ids.add(identifier)
                yield message


def _write_csv(destination: Path, messages) -> int:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile("w", dir=destination.parent, prefix=f".{destination.name}.",
                                  suffix=".tmp", encoding="utf-8", newline="", delete=False)
    path = Path(temporary.name)
    try:
        with temporary as stream:
            writer = csv.writer(stream)
            collected_at = retention.utc_now().isoformat()
            writer.writerow(("source_type", "text", "timestamp", "author_hash", "collected_at"))
            count = 0
            for message in messages:
                writer.writerow((message.source_type, message.text, message.timestamp, message.author_hash, collected_at))
                count += 1
        path.replace(destination)
        return count
    finally:
        path.unlink(missing_ok=True)


def _setting(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise CollectionError(f"Set {name} in the environment before collecting comments.")
    return value


def _destination(profile_id: str, output: Path | None) -> Path:
    destination = DATA_DIR / f"{profile_id}.csv"
    if DATA_DIR.resolve() != DATA_DIR or (output is not None and output.absolute() != destination):
        raise CollectionError(f"Use the git-ignored collection path {destination}.")
    return destination


def _delete_collection(destination: Path) -> None:
    destination.unlink(missing_ok=True)
    for partial in destination.parent.glob(f".{destination.name}.*.tmp"):
        partial.unlink(missing_ok=True)


def _arguments(argv):
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="To collect, set YOUTUBE_API_KEY and a stable, secret YOUTUBE_AUTHOR_SALT. "
               f"New panels accept data for {retention.RETENTION.days} days from collection. "
               "For older collector exports, the comment publication date is the earliest "
               "known collection date. Recollect to use a fresh sample.",
    )
    parser.add_argument("--profile", required=True, help="Festival profile ID")
    parser.add_argument("--output", type=Path, help="Collection path: backend/data/youtube/<profile>.csv")
    parser.add_argument("--delete", action="store_true", help="Remove this profile's local CSV")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = _arguments(argv)
    api = None
    try:
        profile = load_profile(args.profile)
        destination = _destination(profile["id"], args.output)
        if args.delete:
            _delete_collection(destination)
            print(f"No collected CSV remains for {profile['id']}.")
            return 0
        sources = list(_sources(profile))
        if not sources:
            raise CollectionError("This festival profile has no configured YouTube videos or channels.")
        api = CommentThreads(_setting("YOUTUBE_API_KEY"))
        salt = _setting("YOUTUBE_AUTHOR_SALT").encode("utf-8")
        count = _write_csv(destination, _messages(api, sources, salt))
        print(f"Wrote {count} comments to {destination}.")
        return 0
    except (CollectionError, ProfileError) as error:
        print(error, file=sys.stderr)
    except (KeyError, TypeError, AttributeError):
        print("YouTube returned an unexpected comment format.", file=sys.stderr)
    except OSError:
        print("Could not complete the collection. Check the connection and output path.", file=sys.stderr)
    finally:
        if api is not None:
            print(f"YouTube quota units requested: {api.quota_units}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
