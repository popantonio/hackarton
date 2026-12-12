"""Read a CSV without echoing fan text in diagnostics."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import zip_longest

from . import retention

SOURCES = ("comment", "livestream_chat")
_REQUIRED = ("source_type", "text")
_LINK = re.compile(
    r"(?:https?://|mailto:)\S+|(?<![\w@.-])(?:[\w-]+\.)+[a-z]{2,}\b(?:[/?#]\S*)?",
    re.I,
)
_EMAIL = re.compile(r"(?<![\w.'+%-])[\w.'+%-]+@[\w.-]+")
_HANDLE = re.compile(r"@+!?[\w.-]*(?:#\d{4})?")
_PHONE = re.compile(
    r"(?<!\d)(?!\d{4}-\d{2}-\d{2}\b)(?:tel:\s*)?\+?\(?\d(?:[\s()./-]*\d){6,}\)?"
    r"(?:\s*(?:ext\.?|x)\s*\d+)?",
    re.I,
)


@dataclass(frozen=True)
class Message:
    source_type: str
    text: str
    timestamp: str | None
    author_hash: str | None = None
    collected_at: str | None = None


@dataclass
class ImportResult:
    messages: list[Message]
    errors: list[dict]

    @property
    def report(self) -> dict:
        return {
            "accepted": len(self.messages),
            "skipped": len(self.errors),
            "errors": self.errors,
        }


class UploadError(ValueError):
    def __init__(self, message: str, report: dict | None = None):
        super().__init__(message)
        self.report = report


def require_fresh(messages: list[Message]) -> None:
    now = retention.utc_now()
    for stamp in {m.collected_at for m in messages if m.collected_at is not None}:
        error = retention.freshness_error(stamp, now)
        if error:
            raise UploadError(error)


def date_legacy_collection(messages: list[Message]) -> list[Message]:
    # Older collector exports contained only hashed, top-level comments.
    # Publication is the earliest possible collection date for those rows.
    if all(m.source_type == "comment" and m.author_hash for m in messages):
        return [replace(m, collected_at=m.timestamp or "") for m in messages]
    return messages


def clean_text(text: str, *, id_patterns: tuple[re.Pattern[str], ...] = ()) -> str:
    """Normalize fan text, then remove contact details and source-specific identifiers."""
    normalized = unicodedata.normalize("NFKC", text)
    visible = "".join(
        char for char in normalized
        if char.isprintable() or char.isspace()
    )
    for pattern in (_LINK, _EMAIL, _HANDLE, *id_patterns, _PHONE):
        visible = pattern.sub(" ", visible)
    # Keep emoji reactions, but ignore punctuation left by contact removal.
    if any(c.isalnum() or unicodedata.category(c) == "So" for c in visible):
        return " ".join(visible.split())
    return ""


def parse_timestamp(value: str) -> str | None:
    try:
        return datetime.fromisoformat(value.strip()).isoformat()
    except ValueError:
        return None


def _headers(row: list[str]) -> list[str]:
    headers = [field.strip() for field in row]
    missing = [key for key in _REQUIRED if key not in headers]
    if missing:
        raise UploadError("Add the missing CSV header(s) " + ", ".join(missing) + ".")
    if len(set(headers)) != len(headers):
        raise UploadError("Give each CSV column a unique header.")
    return headers


def _parse_message(fields: dict[str, str]) -> Message | str:
    source = fields.get("source_type", "").strip()
    if source not in SOURCES:
        return "Use comment or livestream_chat for source_type."
    text = clean_text(fields.get("text", ""))
    if not text:
        return "Add message text beyond whitespace or contact details."
    author_hash = fields.get("author_hash") or None
    if author_hash is not None and not re.fullmatch(r"[0-9a-f]{64}", author_hash):
        return "Use exactly 64 lowercase hexadecimal characters for author_hash."
    return Message(source, text, parse_timestamp(fields.get("timestamp", "")),
                   author_hash, fields.get("collected_at"))


def _parse_row(headers: list[str], row: list[str]) -> Message | str:
    if not any(field.strip() for field in row):
        return "Blank message."
    if len(row) > len(headers):
        return "Too many fields. Quote messages containing commas."
    return _parse_message(dict(zip_longest(headers, row, fillvalue="")))


def _read_csv(stream: io.StringIO) -> ImportResult:
    reader = csv.reader(stream, strict=True)
    result = ImportResult([], [])
    line = 1
    try:
        headers = _headers(next(reader, []))
        line = reader.line_num + 1
        for row in reader:
            parsed = _parse_row(headers, row)
            if isinstance(parsed, Message):
                result.messages.append(parsed)
            else:
                result.errors.append({"line": line, "reason": parsed})
            line = reader.line_num + 1
    except csv.Error:
        raise UploadError(f"Check CSV quoting and field length at line {line}.") from None
    if not result.messages:
        raise UploadError(
            "No usable rows. Add a nonblank comment or livestream_chat message.",
            result.report,
        )
    if headers == ["source_type", "text", "timestamp", "author_hash"]:
        result.messages = date_legacy_collection(result.messages)
    require_fresh(result.messages)
    return result


def import_csv(data: bytes) -> ImportResult:
    """Parse UTF-8 bytes, preserving collected_at for retention checks on later panels.

    All-hashed comments in the older collector's four-column format use their
    publication dates when their actual collection dates are unavailable.
    """
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadError("Export the CSV using UTF-8 encoding.") from None
    return _read_csv(io.StringIO(decoded, newline=""))
