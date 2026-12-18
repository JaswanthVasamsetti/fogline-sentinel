"""Run a local recovery exercise using only newly created temporary databases."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import json
import sqlite3
import tempfile
import time

from persistence import SQLiteRepository


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def read_records(path):
    # Read-only connections prevent validation from creating or changing files.
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        require(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "Integrity check failed")
        require(db.execute("PRAGMA user_version").fetchone()[0] == 1, "Unexpected schema version")
        tables = {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )}
        require(tables == {"assignments", "assignment_events", "processed_requests"}, "Unexpected tables")
        return {
            table: db.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall()
            for table, key in (("assignments", "asset_id"), ("assignment_events", "event_id"),
                               ("processed_requests", "request_id"))
        }


def copy_database(source, destination):
    # The destination must be new, even within the disposable directory.
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with destination.open("xb"):
            pass
        with closing(sqlite3.connect(destination)) as dst:
            src.backup(dst)


def run_exercise():
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="fogline-recovery-") as directory:
        root = Path(directory).resolve()
        source, backup, restored = (root / name for name in ("source.sqlite3", "backup.sqlite3", "restored.sqlite3"))
        repo = SQLiteRepository(source)
        first, duplicate = repo.assign("FLS-NI-001", "Recovery Demo A", "exercise-1", 0)
        require(not duplicate, "Unexpected duplicate")
        second, duplicate = repo.assign("FLS-NI-001", "Recovery Demo B", "exercise-2", 1)
        require(not duplicate and second["version"] == 2, "Reassignment failed")
        expected = read_records(source)
        snapshot_started_at = datetime.now(timezone.utc).isoformat()
        snapshot_clock = time.monotonic()
        copy_database(source, backup)
        copy_database(backup, restored)
        require(read_records(backup) == expected, "Backup records differ")
        require(read_records(restored) == expected, "Restored records differ")
        recovered = SQLiteRepository(restored)
        require(recovered.current()[0]["assignee"] == "Recovery Demo B", "Current assignment differs")
        require(recovered.events() == repo.events(), "Event history differs")
        replay, duplicate = recovered.assign("FLS-NI-001", "Recovery Demo A", "exercise-1", 0)
        require(duplicate and replay == first, "Request deduplication differs")
        with closing(sqlite3.connect(restored)) as db:
            for statement in ("UPDATE assignment_events SET version = version", "DELETE FROM assignment_events"):
                try:
                    db.execute(statement)
                except sqlite3.IntegrityError:
                    db.rollback()
                else:
                    db.rollback()
                    raise RuntimeError("Restored event history was mutable")
        require(read_records(restored) == expected, "Restored records changed during checks")
        snapshot_age = time.monotonic() - snapshot_clock
    # All connections have closed before the temporary directory is removed.
    return {
        "result": "passed",
        "snapshot_started_at_utc": snapshot_started_at,
        "snapshot_age_seconds_at_validation": round(snapshot_age, 6),
        "exercise_elapsed_seconds": round(time.monotonic() - started, 6),
        "scope": "disposable local databases only",
    }


if __name__ == "__main__":
    print(json.dumps(run_exercise(), indent=2))
