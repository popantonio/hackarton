"""Read a CSV without echoing fan text in diagnostics."""

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime

SOURCES = ("comment", "livestream_chat")
_REQUIRED = ("source_type", "text")
_AUTHOR = re.compile(r"[0-9a-f]{64}")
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
    # A salted HMAC-SHA256 of the platform author ID, never the ID itself.
    author_hash: str | None = None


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


def _clean(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    visible = "".join(
        char for char in normalized
        if char.isprintable() or char.isspace()
    )
    for pattern in (_LINK, _EMAIL, _HANDLE, _PHONE):
        visible = pattern.sub(" ", visible)
    # Keep emoji reactions, but ignore punctuation left by contact removal.
    if any(c.isalnum() or unicodedata.category(c) == "So" for c in visible):
        return " ".join(visible.split())
    return ""


def _timestamp(value: str) -> str | None:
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


def _parse_row(headers: list[str], row: list[str]) -> Message | str:
    if not any(field.strip() for field in row):
        return "Blank message."
    if len(row) > len(headers):
        return "Too many fields. Quote messages containing commas."
    fields = dict(zip(headers, row))
    source = fields.get("source_type", "").strip()
    if source not in SOURCES:
        return "Use comment or livestream_chat for source_type."
    author = fields.get("author_hash", "").strip() or None
    if author is not None and not _AUTHOR.fullmatch(author):
        return "Use a 64-character lowercase hex author_hash or leave it blank."
    text = _clean(fields.get("text", ""))
    if not text:
        return "Add message text beyond whitespace or contact details."
    return Message(source, text, _timestamp(fields.get("timestamp", "")), author)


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
    return result


def import_csv(data: bytes) -> ImportResult:
    """Parse UTF-8 bytes. Only the report is intended for display."""
    try:
        decoded = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UploadError("Export the CSV using UTF-8 encoding.") from None
    return _read_csv(io.StringIO(decoded, newline=""))
