import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from persistence import SQLiteRepository
from recovery_exercise import run_exercise


class SQLiteRecoveryTests(unittest.TestCase):
    def test_controlled_recovery_exercise(self):
        result = run_exercise()
        self.assertEqual(result["result"], "passed")
        self.assertGreaterEqual(result["snapshot_age_seconds_at_validation"], 0)
        self.assertGreaterEqual(result["exercise_elapsed_seconds"], result["snapshot_age_seconds_at_validation"])
        self.assertIn("+00:00", result["snapshot_started_at_utc"])

    def test_backup_and_restore_preserve_assignment_history_and_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            source = root / "source.sqlite3"
            backup = root / "backup.sqlite3"
            restored = root / "restored.sqlite3"
            allowed = {source, backup, restored}
            connect = sqlite3.connect
            opened = set()

            def temporary_connect(path, *args, **kwargs):
                resolved = Path(path).resolve()
                self.assertIn(resolved, allowed, "Only disposable databases may be opened")
                opened.add(resolved)
                return connect(path, *args, **kwargs)

            def snapshot(path):
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(db.execute("PRAGMA integrity_check").fetchall(), [("ok",)])
                    self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                    tables = {row[0] for row in db.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
                    )}
                    self.assertEqual(tables, {"assignments", "assignment_events", "processed_requests"})
                    return {
                        table: db.execute(f"SELECT * FROM {table} ORDER BY {key}").fetchall()
                        for table, key in (("assignments", "asset_id"),
                                           ("assignment_events", "event_id"),
                                           ("processed_requests", "request_id"))
                    }

            with patch("sqlite3.connect", side_effect=temporary_connect):
                repo = SQLiteRepository(source)
                first, duplicate = repo.assign("FLS-NI-001", "Demo Team A", "recovery-1", 0)
                self.assertFalse(duplicate)
                second, duplicate = repo.assign("FLS-NI-001", "Demo Team B", "recovery-2", 1)
                self.assertFalse(duplicate)
                self.assertEqual((first["version"], second["version"]), (1, 2))
                self.assertEqual(second["previous_assignee"], "Demo Team A")
                for event in (first, second):
                    self.assertEqual(datetime.fromisoformat(event["created_at"]).utcoffset(), timedelta(0))
                current, events = repo.current(), repo.events()
                original = snapshot(source)
                self.assertEqual(len(original["processed_requests"]), 2)
                self.assertEqual(len(original["assignment_events"]), 2)

                with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(backup)) as dst:
                    src.backup(dst)
                with closing(sqlite3.connect(backup)) as src, closing(sqlite3.connect(restored)) as dst:
                    src.backup(dst)

                self.assertEqual(snapshot(backup), original)
                self.assertEqual(snapshot(restored), original)
                recovered = SQLiteRepository(restored)
                self.assertEqual(recovered.current(), current)
                self.assertEqual(recovered.events(), events)
                self.assertEqual({e["event_id"] for e in events}, {first["event_id"], second["event_id"]})
                result, duplicate = recovered.assign("FLS-NI-001", "Demo Team A", "recovery-1", 0)
                self.assertTrue(duplicate)
                self.assertEqual(result, first)
                self.assertEqual(snapshot(restored), original)
                with closing(sqlite3.connect(restored)) as db:
                    payload, result = db.execute(
                        "SELECT payload, result FROM processed_requests WHERE request_id = ?", ("recovery-1",)
                    ).fetchone()
                    self.assertEqual(json.loads(payload), ["FLS-NI-001", "Demo Team A", 0])
                    self.assertEqual(json.loads(result), first)
                self.assertEqual(opened, allowed)


if __name__ == "__main__":
    unittest.main()
