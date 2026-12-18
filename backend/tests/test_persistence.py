import json
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import lambda_handler
from persistence import AssignmentConflict, SQLiteRepository, StorageUnavailable

ASSET = "FLS-NI-001"


class PersistenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "assignments.sqlite3"
        self.repo = SQLiteRepository(self.path)

    def test_reopen_reassign_and_dashboard(self):
        first, _ = self.repo.assign(ASSET, "First", "request-1", 0)
        reopened = SQLiteRepository(self.path)
        second, _ = reopened.assign(ASSET, "Second", "request-2", 1)
        self.assertEqual((first["version"], second["version"]), (1, 2))
        self.assertEqual(second["previous_assignee"], "First")
        with patch("app.get_repository", return_value=reopened):
            response = lambda_handler({"path": "/api/dashboard"})
        data = json.loads(response["body"])
        self.assertEqual(next(a["assigned_to"] for a in data["assets"] if a["id"] == ASSET), "Second")
        self.assertEqual(data["events"][0]["event_id"], second["event_id"])

    def test_duplicate_and_conflicts(self):
        first, duplicate = self.repo.assign(ASSET, "First", "request-1", 0)
        self.assertFalse(duplicate)
        again, duplicate = SQLiteRepository(self.path).assign(ASSET, "First", "request-1", 0)
        self.assertTrue(duplicate)
        self.assertEqual(first, again)
        with self.assertRaises(AssignmentConflict):
            self.repo.assign(ASSET, "Other", "request-1", 0)
        with self.assertRaises(AssignmentConflict):
            self.repo.assign(ASSET, "Other", "request-2", 0)
        self.assertEqual(len(self.repo.events()), 1)

    def test_immutable_history_and_atomic_rollback(self):
        self.repo.assign(ASSET, "First", "request-1")
        with closing(sqlite3.connect(self.path)) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM assignment_events")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE assignment_events SET version = 9")
            db.execute("CREATE TRIGGER fail_request BEFORE INSERT ON processed_requests BEGIN SELECT RAISE(ABORT, 'test failure'); END")
            db.commit()
        with self.assertRaises(StorageUnavailable):
            self.repo.assign(ASSET, "Second", "request-2")
        self.assertEqual(self.repo.current()[0]["assignee"], "First")
        self.assertEqual(len(self.repo.events()), 1)

    def test_api_validation_conflicts_and_storage_failure(self):
        def post(payload):
            return lambda_handler({"path": "/api/assignments", "httpMethod": "POST", "body": json.dumps(payload)})
        with patch("app.get_repository", return_value=self.repo):
            self.assertEqual(post({"asset_id": "invalid", "assignee": "A"})["statusCode"], 400)
            payload = {"asset_id": ASSET, "assignee": "A", "request_id": "r", "expected_version": 0}
            self.assertEqual(post(payload)["statusCode"], 201)
            self.assertEqual(post(payload)["statusCode"], 200)
            self.assertEqual(post({**payload, "assignee": "B"})["statusCode"], 409)
            self.assertEqual(post({**payload, "request_id": "other"})["statusCode"], 409)
            legacy = json.loads(post({"asset_id": ASSET, "assignee": "B"})["body"])
            self.assertTrue(legacy["request_id"])
        with patch("app.get_repository", side_effect=StorageUnavailable("internal")):
            response = post({"asset_id": ASSET, "assignee": "A"})
            self.assertEqual(response["statusCode"], 503)
            self.assertNotIn("internal", response["body"])

    def test_schema_version(self):
        self.repo.current()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
            db.execute("PRAGMA user_version = 2")
        with self.assertRaises(StorageUnavailable):
            self.repo.current()


if __name__ == "__main__":
    unittest.main()
