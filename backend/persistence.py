"""Storage-neutral assignment contract and local SQLite implementation."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol
import json
import os
import sqlite3
import uuid


class AssignmentConflict(Exception):
    """The request ID or expected assignment version conflicts."""


class StorageUnavailable(Exception):
    """The assignment store could not complete an operation."""


class AssignmentRepository(Protocol):
    def assign(self, asset_id: str, assignee: str, request_id: str, expected_version: int | None = None) -> tuple[dict[str, Any], bool]: ...
    def current(self) -> list[dict[str, Any]]: ...
    def events(self, limit: int = 20) -> list[dict[str, Any]]: ...


def database_path() -> Path:
    configured = os.environ.get("FOGLINE_DB_PATH")
    return Path(configured).expanduser().resolve() if configured else Path(__file__).resolve().parent / "data" / "fogline.sqlite3"


class SQLiteRepository:
    def __init__(self, path: Path):
        self.path = Path(path)

    @contextmanager
    def _connection(self):
        connection = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(self.path, timeout=5, isolation_level=None)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            self._migrate(connection)
            yield connection
        except (sqlite3.Error, OSError) as exc:
            raise StorageUnavailable("Assignment storage unavailable") from exc
        finally:
            if connection is not None:
                connection.close()

    @staticmethod
    def _migrate(db):
        db.execute("BEGIN IMMEDIATE")
        try:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise StorageUnavailable("Unsupported assignment schema version")
            if version == 0:
                statements = (
                    "CREATE TABLE assignments (asset_id TEXT PRIMARY KEY, assignee TEXT NOT NULL, version INTEGER NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)",
                    "CREATE TABLE assignment_events (event_id TEXT PRIMARY KEY, asset_id TEXT NOT NULL, version INTEGER NOT NULL, created_at TEXT NOT NULL, record TEXT NOT NULL, UNIQUE(asset_id, version))",
                    "CREATE INDEX events_recent ON assignment_events(created_at DESC, event_id DESC)",
                    "CREATE TABLE processed_requests (request_id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL)",
                    "CREATE TRIGGER immutable_event_update BEFORE UPDATE ON assignment_events BEGIN SELECT RAISE(ABORT, 'immutable event'); END",
                    "CREATE TRIGGER immutable_event_delete BEFORE DELETE ON assignment_events BEGIN SELECT RAISE(ABORT, 'immutable event'); END",
                    "PRAGMA user_version = 1",
                )
                for statement in statements:
                    db.execute(statement)
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise

    def assign(self, asset_id, assignee, request_id, expected_version=None):
        payload = json.dumps([asset_id, assignee, expected_version], separators=(",", ":"))
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                previous = db.execute("SELECT payload, result FROM processed_requests WHERE request_id = ?", (request_id,)).fetchone()
                if previous:
                    if previous["payload"] != payload:
                        raise AssignmentConflict("Request ID was already used for different content")
                    result = json.loads(previous["result"])
                    db.execute("COMMIT")
                    return result, True
                current = db.execute("SELECT * FROM assignments WHERE asset_id = ?", (asset_id,)).fetchone()
                version = current["version"] if current else 0
                if expected_version is not None and expected_version != version:
                    raise AssignmentConflict("Assignment version has changed")
                timestamp = datetime.now(timezone.utc).isoformat()
                result = {"asset_id": asset_id, "assignee": assignee, "created_at": timestamp,
                          "type": "inspection_reassigned" if current else "inspection_assigned",
                          "simulated": True, "request_id": request_id, "event_id": str(uuid.uuid4()),
                          "version": version + 1, "previous_assignee": current["assignee"] if current else None}
                db.execute("INSERT INTO assignments VALUES (?, ?, ?, ?, ?) ON CONFLICT(asset_id) DO UPDATE SET assignee=excluded.assignee, version=excluded.version, updated_at=excluded.updated_at",
                           (asset_id, assignee, version + 1, current["created_at"] if current else timestamp, timestamp))
                encoded = json.dumps(result, sort_keys=True)
                db.execute("INSERT INTO assignment_events VALUES (?, ?, ?, ?, ?)", (result["event_id"], asset_id, version + 1, timestamp, encoded))
                db.execute("INSERT INTO processed_requests VALUES (?, ?, ?)", (request_id, payload, encoded))
                db.execute("COMMIT")
                return result, False
            except Exception:
                db.execute("ROLLBACK")
                raise

    def current(self):
        with self._connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM assignments ORDER BY asset_id")]

    def events(self, limit=20):
        with self._connection() as db:
            return [json.loads(row["record"]) for row in db.execute(
                "SELECT record FROM assignment_events ORDER BY created_at DESC, asset_id DESC, version DESC, event_id DESC LIMIT ?", (limit,))]
