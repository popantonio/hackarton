"""Workspace-scoped persistence for pilot uploads and their derived panels."""

import json
import sqlite3
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .importer import Message, date_legacy_collection, import_csv
from .panel import build_panel

_SCHEMA = """
PRAGMA foreign_keys = ON;
PRAGMA secure_delete = ON;
CREATE TABLE IF NOT EXISTS uploads (
    workspace_id TEXT NOT NULL,
    upload_id TEXT NOT NULL,
    report TEXT NOT NULL,
    messages TEXT NOT NULL,
    granted_by TEXT,
    granted_at TEXT,
    PRIMARY KEY (workspace_id, upload_id)
);
CREATE TABLE IF NOT EXISTS panels (
    workspace_id TEXT NOT NULL,
    panel_id TEXT NOT NULL,
    panel TEXT NOT NULL,
    PRIMARY KEY (workspace_id, panel_id)
);
CREATE TABLE IF NOT EXISTS panel_inputs (
    workspace_id TEXT NOT NULL,
    panel_id TEXT NOT NULL,
    upload_id TEXT NOT NULL,
    PRIMARY KEY (workspace_id, panel_id, upload_id),
    FOREIGN KEY (workspace_id, panel_id) REFERENCES panels ON DELETE CASCADE,
    FOREIGN KEY (workspace_id, upload_id) REFERENCES uploads ON DELETE RESTRICT
);
CREATE INDEX IF NOT EXISTS by_upload ON panel_inputs (workspace_id, upload_id);
"""


class NotFoundError(LookupError):
    """Missing and out-of-workspace records have the same external behavior."""


def _stored_message(message: Message) -> dict:
    fields = asdict(message)
    if message.author_hash is None:
        del fields["author_hash"]
        if message.collected_at is None:
            del fields["collected_at"]
    return fields


def _restore_messages(data: str) -> list[Message]:
    rows = json.loads(data)
    messages = [Message(**fields) for fields in rows]
    if all("collected_at" not in fields for fields in rows):
        return date_legacy_collection(messages)
    return messages


class AudienceStore:
    """Bind one connection to an organizer and workspace from trusted context."""

    def __init__(self, database: str | Path, *, workspace_id: str, organizer_id: str):
        if not workspace_id.strip() or not organizer_id.strip():
            raise ValueError("Provide both a workspace and an organizer.")
        self._workspace = workspace_id
        self._organizer = organizer_id
        self._db = sqlite3.connect(database)
        self._db.row_factory = sqlite3.Row
        self._db.executescript(_SCHEMA)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._db.close()

    def upload(self, data: bytes) -> dict:
        result = import_csv(data)
        upload_id = uuid4().hex
        messages = [_stored_message(m) for m in result.messages]
        with self._db:
            self._db.execute(
                """INSERT INTO uploads (workspace_id, upload_id, report, messages)
                   VALUES (?, ?, ?, ?)""",
                (self._workspace, upload_id, json.dumps(result.report), json.dumps(messages)),
            )
        return {"upload_id": upload_id, **result.report, "permission": None}

    def get_upload(self, upload_id: str) -> dict:
        row = self._db.execute(
            """SELECT report, granted_by, granted_at FROM uploads
               WHERE workspace_id = ? AND upload_id = ?""",
            (self._workspace, upload_id),
        ).fetchone()
        if row is None:
            raise NotFoundError("Upload not found.")
        permission = None
        if row["granted_at"]:
            permission = {"granted_by": row["granted_by"], "granted_at": row["granted_at"]}
        return {"upload_id": upload_id, **json.loads(row["report"]), "permission": permission}

    def grant_permission(self, upload_id: str) -> dict:
        """Record explicit permission for audience generation. Preserve the first grant."""
        with self._db:
            self._db.execute(
                """UPDATE uploads SET granted_by = ?, granted_at = ?
                   WHERE workspace_id = ? AND upload_id = ? AND granted_at IS NULL""",
                (self._organizer, datetime.now(timezone.utc).isoformat(),
                 self._workspace, upload_id),
            )
            return self.get_upload(upload_id)

    def _permitted_messages(self, upload_id: str) -> list[Message]:
        if self.get_upload(upload_id)["permission"] is None:
            raise PermissionError("Record permission for each upload before generating a panel.")
        row = self._db.execute(
            "SELECT messages FROM uploads WHERE workspace_id = ? AND upload_id = ?",
            (self._workspace, upload_id),
        ).fetchone()
        return _restore_messages(row["messages"])

    def generate(self, upload_ids: list[str], *, seed: int) -> dict:
        if not upload_ids or len(set(upload_ids)) != len(upload_ids):
            raise ValueError("Supply at least one upload and include each ID only once.")
        inputs = sorted(upload_ids)
        panel_id = uuid4().hex
        with self._db:
            # Serialize permission checks and persistence with concurrent deletions.
            self._db.execute("BEGIN IMMEDIATE")
            messages = [m for uid in inputs for m in self._permitted_messages(uid)]
            panel = build_panel(messages, seed=seed)
            self._db.execute(
                "INSERT INTO panels (workspace_id, panel_id, panel) VALUES (?, ?, ?)",
                (self._workspace, panel_id, json.dumps(panel)),
            )
            self._db.executemany(
                "INSERT INTO panel_inputs (workspace_id, panel_id, upload_id) VALUES (?, ?, ?)",
                [(self._workspace, panel_id, uid) for uid in inputs],
            )
        return {"panel_id": panel_id, "upload_ids": inputs, "panel": panel}

    def get_panel(self, panel_id: str) -> dict:
        with self._db:
            self._db.execute("BEGIN")
            row = self._db.execute(
                "SELECT panel FROM panels WHERE workspace_id = ? AND panel_id = ?",
                (self._workspace, panel_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("Panel not found.")
            inputs = self._db.execute(
                """SELECT upload_id FROM panel_inputs
                   WHERE workspace_id = ? AND panel_id = ? ORDER BY upload_id""",
                (self._workspace, panel_id),
            )
            return {
                "panel_id": panel_id,
                "upload_ids": [r["upload_id"] for r in inputs],
                "panel": json.loads(row["panel"]),
            }

    def delete_upload(self, upload_id: str) -> dict:
        """Remove every affected panel, including panels built from mixed uploads."""
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            upload = self.get_upload(upload_id)
            affected = self._db.execute(
                """SELECT panel_id, panel FROM panels
                   JOIN panel_inputs USING (workspace_id, panel_id)
                   WHERE workspace_id = ? AND upload_id = ? ORDER BY panel_id""",
                (self._workspace, upload_id),
            )
            counts = {
                row["panel_id"]: json.loads(row["panel"])["persona_count"] for row in affected
            }
            self._db.executemany(
                "DELETE FROM panels WHERE workspace_id = ? AND panel_id = ?",
                [(self._workspace, pid) for pid in counts],
            )
            self._db.execute(
                "DELETE FROM uploads WHERE workspace_id = ? AND upload_id = ?",
                (self._workspace, upload_id),
            )
        return {
            "upload_id": upload_id,
            "deleted_messages": upload["accepted"],
            "deleted_panel_ids": list(counts),
            "deleted_personas": sum(counts.values()),
        }
