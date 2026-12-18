import copy
import json
import os
import sys
import tempfile
import threading
import unittest
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import get_repository, lambda_handler
from dynamodb_repository import DynamoDBRepository
from persistence import AssignmentConflict, SQLiteRepository, StorageUnavailable


class ClientError(Exception):
    def __init__(self, code, reasons=None):
        self.response = {"Error": {"Code": code}}
        if reasons is not None:
            self.response["CancellationReasons"] = reasons


def canceled(*codes):
    return ClientError("TransactionCanceledException", [{"Code": code} for code in codes])


class MemoryDynamo:
    """Small offline double for the exact low-level operations used by the adapter."""
    def __init__(self):
        self.items = {}
        self.lock = threading.Lock()
        self.failures = deque()
        self.transactions = []
        self.current_barrier = None
        self.barrier_reads = 0

    def get_item(self, *, TableName, Key, ConsistentRead):
        if not ConsistentRead:
            raise ValueError("Expected consistent read")
        key = (Key["PK"]["S"], Key["SK"]["S"])
        with self.lock:
            item = copy.deepcopy(self.items.get(key))
            barrier = None
            if key[0] == "ASSIGNMENTS" and self.current_barrier and self.barrier_reads < 2:
                self.barrier_reads += 1
                barrier = self.current_barrier
        if barrier:
            barrier.wait(timeout=3)
        return {"Item": item} if item else {}

    def transact_write_items(self, **transaction):
        with self.lock:
            self.transactions.append(copy.deepcopy(transaction))
            failure = self.failures.popleft() if self.failures else None
            if isinstance(failure, Exception):
                raise failure
            if failure == "timeout":
                raise TimeoutError()
            if failure == "fatal":
                raise ClientError("ValidationException")
            pending = {}
            for index, action in enumerate(transaction["TransactItems"]):
                put = action["Put"]
                item = put["Item"]
                key = (item["PK"]["S"], item["SK"]["S"])
                old = self.items.get(key)
                condition = put["ConditionExpression"]
                if condition == "attribute_not_exists(PK)":
                    valid = old is None
                elif condition == "#v = :v":
                    valid = old is not None and old["version"] == put["ExpressionAttributeValues"][":v"]
                else:
                    raise ValueError("Unexpected condition")
                if not valid or key in pending:
                    reasons = ["None"] * 3
                    reasons[index] = "ConditionalCheckFailed"
                    raise canceled(*reasons)
                pending[key] = copy.deepcopy(item)
            self.items.update(pending)
            if failure == "committed_timeout":
                raise TimeoutError()
            return {}

    def query(self, *, TableName, KeyConditionExpression, ExpressionAttributeValues,
              ConsistentRead, ScanIndexForward, ExclusiveStartKey=None, Limit=None):
        if KeyConditionExpression != "PK = :pk" or not ConsistentRead:
            raise ValueError("Unexpected query")
        pk = ExpressionAttributeValues[":pk"]["S"]
        with self.lock:
            keys = sorted((k for k in self.items if k[0] == pk), reverse=not ScanIndexForward)
            if ExclusiveStartKey:
                start = (ExclusiveStartKey["PK"]["S"], ExclusiveStartKey["SK"]["S"])
                keys = keys[keys.index(start) + 1:]
            size = min(2, Limit) if Limit is not None else 2
            selected = keys[:size]
            result = {"Items": [copy.deepcopy(self.items[k]) for k in selected]}
            if len(keys) > size:
                last = selected[-1]
                result["LastEvaluatedKey"] = {"PK": {"S": last[0]}, "SK": {"S": last[1]}}
            return result


class RepositoryContract:
    def test_assignment_replay_and_conflicts(self):
        self.assertEqual(self.repo.current(), [])
        self.assertEqual(self.repo.events(), [])
        first, duplicate = self.repo.assign("FLS-NI-001", "Team A", "one", 0)
        self.assertFalse(duplicate)
        second, duplicate = self.repo.assign("FLS-NI-001", "Team B", "two", 1)
        self.assertFalse(duplicate)
        self.assertEqual((second["version"], second["previous_assignee"]), (2, "Team A"))
        self.assertEqual(self.repo.assign("FLS-NI-001", "Team A", "one", 0), (first, True))
        with self.assertRaises(AssignmentConflict):
            self.repo.assign("FLS-NI-001", "Other", "one", 0)
        with self.assertRaises(AssignmentConflict):
            self.repo.assign("FLS-NI-001", "Other", "three", 0)
        self.assertEqual(self.repo.current()[0]["assignee"], "Team B")
        self.assertEqual(self.repo.events(), [second, first])

    def test_concurrent_versions_and_duplicate_requests(self):
        def attempt(i):
            try:
                return self.repo.assign("FLS-NI-001", "Team " + str(i), "r" + str(i), 0)
            except AssignmentConflict:
                return None
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(attempt, range(4)))
        self.assertEqual(sum(r is not None for r in results), 1)
        def replay(_):
            return self.repo.assign("FLS-NI-002", "Team C", "shared", 0)
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(replay, range(4)))
        self.assertEqual(sum(not duplicate for _, duplicate in results), 1)
        self.assertTrue(all(record == results[0][0] for record, _ in results))
        self.assertEqual(len(self.repo.events()), 2)

    def test_order_limits_and_api(self):
        for i in range(5):
            self.repo.assign("FLS-NI-001", "Team " + str(i), "request-" + str(i), i)
        self.assertEqual([e["version"] for e in self.repo.events(3)], [5, 4, 3])
        self.assertEqual(self.repo.events(0), [])
        def post(payload):
            return lambda_handler({"path": "/api/assignments", "httpMethod": "POST", "body": json.dumps(payload)})
        with patch("app.get_repository", return_value=self.repo):
            payload = {"asset_id": "FLS-NI-002", "assignee": "Team", "request_id": "api", "expected_version": 0}
            response = post(payload)
            self.assertEqual(response["statusCode"], 201)
            replay = post(payload)
            self.assertEqual(replay["statusCode"], 200)
            self.assertEqual(json.loads(response["body"]), json.loads(replay["body"]))
            self.assertEqual(post({**payload, "assignee": "Other"})["statusCode"], 409)
            self.assertEqual(post({**payload, "asset_id": "invalid"})["statusCode"], 400)
            dashboard = json.loads(lambda_handler({"path": "/api/dashboard"})["body"])
            asset = next(a for a in dashboard["assets"] if a["id"] == "FLS-NI-001")
            self.assertEqual((asset["assigned_to"], asset["assignment_version"]), ("Team 4", 5))


class SQLiteContractTests(RepositoryContract, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repo = SQLiteRepository(Path(directory.name) / "contract.sqlite3")


class DynamoContractTests(RepositoryContract, unittest.TestCase):
    def setUp(self):
        self.client = MemoryDynamo()
        self.repo = DynamoDBRepository(self.client, "test", max_attempts=10, sleep=lambda _: None)

    def test_transaction_and_uncertain_outcome(self):
        self.client.failures.extend(["timeout", "committed_timeout"])
        result, duplicate = self.repo.assign("FLS-NI-001", "A", "one", 0)
        self.assertTrue(duplicate)
        self.assertEqual(result["version"], 1)
        self.assertEqual(self.client.transactions[0], self.client.transactions[1])
        self.assertEqual(len(self.client.transactions[0]["TransactItems"]), 3)
        self.assertEqual(len(self.client.items), 3)
        self.assertEqual(self.repo.assign("FLS-NI-001", "A", "one", 0), (result, True))

    def test_failure_is_atomic_and_maps_to_503(self):
        self.client.failures.append("fatal")
        with self.assertRaises(StorageUnavailable):
            self.repo.assign("FLS-NI-001", "A", "one")
        self.assertEqual(self.client.items, {})
        self.client.failures.append("fatal")
        with patch("app.get_repository", return_value=self.repo):
            response = lambda_handler({"path": "/api/assignments", "httpMethod": "POST",
                                       "body": json.dumps({"asset_id": "FLS-NI-001", "assignee": "A"})})
        self.assertEqual(response["statusCode"], 503)
        self.assertEqual(json.loads(response["body"]), {"error": "Assignment storage unavailable"})

    def test_retry_exhaustion(self):
        self.client.failures.extend(["timeout"] * 3)
        repo = DynamoDBRepository(self.client, "test", max_attempts=3, sleep=lambda _: None)
        with self.assertRaises(StorageUnavailable):
            repo.assign("FLS-NI-001", "A", "one")
        self.assertEqual(len(self.client.transactions), 3)
        self.assertEqual(self.client.items, {})

    def test_cancellation_classification(self):
        cases = (
            (canceled("ConditionalCheckFailed", "None", "None"), True),
            (canceled("None", "None", "ConditionalCheckFailed"), True),
            (canceled("None", "TransactionConflict", "None"), True),
            (canceled("ProvisionedThroughputExceeded", "None", "None"), True),
            (canceled("None", "ThrottlingError", "None"), True),
            (canceled("ThrottlingError", "None", "None"), True),
            (canceled("None", "ValidationError", "None"), False),
            (canceled("None", "ConditionalCheckFailed", "None"), False),
            (canceled("None", "FutureReason", "None"), False),
            (ClientError("TransactionCanceledException"), False),
            (canceled("None", "TransactionConflict"), False),
            (ClientError("TransactionCanceledException", [{"Code": "None"}, {}, {"Code": "None"}]), False),
        )
        for error, retry in cases:
            with self.subTest(reasons=error.response.get("CancellationReasons")):
                client = MemoryDynamo()
                client.failures.append(error)
                repo = DynamoDBRepository(client, "test", sleep=lambda _: None)
                if retry:
                    result, _ = repo.assign("FLS-NI-001", "A", "one", 0)
                    self.assertEqual(result["version"], 1)
                    self.assertEqual(len(client.transactions), 2)
                else:
                    with self.assertRaises(StorageUnavailable):
                        repo.assign("FLS-NI-001", "A", "one", 0)
                    self.assertEqual(len(client.transactions), 1)
                    self.assertEqual(client.items, {})

    def test_service_retry_preserves_transaction_token(self):
        self.client.failures.append(ClientError("ThrottlingException"))
        result, duplicate = self.repo.assign("FLS-NI-001", "A", "one", 0)
        self.assertFalse(duplicate)
        self.assertEqual(result["version"], 1)
        self.assertEqual(self.client.transactions[0], self.client.transactions[1])

    def test_corrupt_request_records_return_storage_error(self):
        self.repo.assign("FLS-NI-001", "A", "one", 0)
        item = self.client.items[("REQUEST#one", "RESULT")]
        original = copy.deepcopy(item)
        invalid = (
            {"result": {"S": "{broken"}},
            {"result": {"S": "null"}},
            {"result": {"S": "{}"}},
            {"result": {"N": "1"}},
            {"payload": {"S": "not json"}},
            {"payload": None},
        )
        payload = {"asset_id": "FLS-NI-001", "assignee": "A", "request_id": "one", "expected_version": 0}
        for changes in invalid:
            with self.subTest(fields=list(changes)):
                item.clear()
                item.update(copy.deepcopy(original))
                item.update(changes)
                with self.assertRaises(StorageUnavailable):
                    self.repo.assign("FLS-NI-001", "A", "one", 0)
                with patch("app.get_repository", return_value=self.repo):
                    response = lambda_handler({"path": "/api/assignments", "httpMethod": "POST",
                                               "body": json.dumps(payload)})
                self.assertEqual(response["statusCode"], 503)
                self.assertEqual(json.loads(response["body"]), {"error": "Assignment storage unavailable"})
        self.assertEqual(len(self.client.transactions), 1)

    def test_corrupt_assignment_query_records(self):
        self.repo.assign("FLS-NI-001", "A", "one", 0)
        key = ("ASSIGNMENTS", "ASSET#FLS-NI-001")
        original = copy.deepcopy(self.client.items[key])
        invalid = (
            {"assignee": None}, {"asset_id": {"N": "1"}}, {"PK": None},
            {"version": {"N": "0"}}, {"version": {"S": "1"}},
            {"version": {"N": True}},
            {"created_at": {"S": "not a timestamp"}},
            {"updated_at": {"S": "2026-01-01T00:00:00"}},
            {"SK": {"S": "ASSET#other"}},
        )
        for changes in invalid:
            with self.subTest(fields=list(changes)):
                self.client.items[key] = {**copy.deepcopy(original), **changes}
                with self.assertRaises(StorageUnavailable):
                    self.repo.current()
                with self.assertRaises(StorageUnavailable):
                    self.repo.assign("FLS-NI-001", "B", "new", 0)
                with patch("app.get_repository", return_value=self.repo):
                    response = lambda_handler({"path": "/api/dashboard",
                                               "queryStringParameters": {"mode": "synthetic"}})
                    update = lambda_handler({"path": "/api/assignments", "httpMethod": "POST",
                                             "body": json.dumps({"asset_id": "FLS-NI-001", "assignee": "B",
                                                                 "request_id": "new", "expected_version": 0})})
                self.assertEqual(response["statusCode"], 503)
                self.assertEqual(json.loads(response["body"]), {"error": "Assignment storage unavailable"})
                self.assertEqual(update["statusCode"], 503)
                self.assertEqual(json.loads(update["body"]), {"error": "Assignment storage unavailable"})
        self.client.items[key] = original
        self.assertEqual(self.repo.current()[0]["version"], 1)

    def test_malformed_query_pages_return_storage_error(self):
        for page in (None, {}, {"Items": None}, {"Items": [], "LastEvaluatedKey": "invalid"}):
            with self.subTest(page=page), patch.object(self.client, "query", return_value=page):
                for read in (self.repo.current, self.repo.events):
                    with self.assertRaises(StorageUnavailable):
                        read()

    def test_corrupt_event_query_records(self):
        self.repo.assign("FLS-NI-001", "A", "one", 0)
        key = next(key for key in self.client.items if key[0] == "EVENTS")
        original = copy.deepcopy(self.client.items[key])
        record = json.loads(original["record"]["S"])
        invalid_records = (
            {"S": "{broken"}, {"S": "null"}, {"S": "[]"}, {"N": "1"},
            {"S": json.dumps({k: v for k, v in record.items() if k != "event_id"})},
            {"S": json.dumps({**record, "version": True})},
            {"S": json.dumps({**record, "assignee": 42})},
            {"S": json.dumps({**record, "created_at": "invalid"})},
            {"S": json.dumps({**record, "type": "unexpected"})},
            {"S": json.dumps({**record, "event_id": "different"})},
            None,
        )
        for encoded in invalid_records:
            with self.subTest(record_type=type(encoded).__name__):
                self.client.items[key] = {**copy.deepcopy(original), "record": encoded}
                with self.assertRaises(StorageUnavailable):
                    self.repo.events()
                with patch("app.get_repository", return_value=self.repo):
                    for path in ("/api/events", "/api/dashboard"):
                        response = lambda_handler({"path": path, "queryStringParameters": {"mode": "synthetic"}})
                        self.assertEqual(response["statusCode"], 503)
                        self.assertEqual(json.loads(response["body"]), {"error": "Assignment storage unavailable"})
        self.client.items[key] = original
        self.assertEqual(self.repo.events(), [record])

    def test_retry_deadline_before_reads_and_transaction(self):
        for stop_after in (1, 2):
            with self.subTest(stop_after=stop_after):
                client = MemoryDynamo()
                now, reads = [0.0], []
                get = client.get_item
                def slow_get(**kwargs):
                    reads.append(kwargs)
                    response = get(**kwargs)
                    if len(reads) == stop_after:
                        now[0] = 2.0
                    return response
                repo = DynamoDBRepository(client, "test", retry_seconds=1, clock=lambda: now[0])
                with patch.object(client, "get_item", side_effect=slow_get):
                    with self.assertRaises(StorageUnavailable):
                        repo.assign("FLS-NI-001", "A", "one", 0)
                self.assertEqual(len(reads), stop_after)
                self.assertEqual(client.transactions, [])

    def test_expired_uncertain_write_does_not_read_or_retry(self):
        now = [0.0]
        repo = DynamoDBRepository(self.client, "test", retry_seconds=1, clock=lambda: now[0])
        def timeout(**kwargs):
            now[0] = 2.0
            raise TimeoutError()
        with patch.object(self.client, "get_item", wraps=self.client.get_item) as reads, \
             patch.object(self.client, "transact_write_items", side_effect=timeout) as writes:
            with self.assertRaises(StorageUnavailable):
                repo.assign("FLS-NI-001", "A", "one", 0)
        self.assertEqual(reads.call_count, 2)
        self.assertEqual(writes.call_count, 1)

    def test_paginated_current_and_events(self):
        for i in range(5):
            self.repo.assign("asset-" + str(i), "Team", "request-" + str(i))
        self.assertEqual([r["asset_id"] for r in self.repo.current()], ["asset-" + str(i) for i in range(5)])
        self.assertEqual(len(self.repo.events()), 5)
        self.assertEqual(len(self.repo.events(3)), 3)

    def test_forced_concurrent_reassignment_retries(self):
        self.repo.assign("FLS-NI-001", "Initial", "initial", 0)
        self.client.current_barrier = threading.Barrier(2)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda i: self.repo.assign("FLS-NI-001", "Team " + str(i), "change-" + str(i)),
                range(2),
            ))
        self.assertEqual(sorted(record["version"] for record, _ in results), [2, 3])
        self.assertEqual(self.repo.current()[0]["version"], 3)
        self.assertEqual(len(self.repo.events()), 3)

    def test_forced_same_version_and_conflicting_request_races(self):
        for shared_id in (False, True):
            with self.subTest(shared_id=shared_id):
                client = MemoryDynamo()
                repo = DynamoDBRepository(client, "test", max_attempts=10, sleep=lambda _: None)
                client.current_barrier = threading.Barrier(2)
                def attempt(i):
                    try:
                        return repo.assign("FLS-NI-001", "Team " + str(i),
                                           "shared" if shared_id else "r" + str(i), 0)
                    except AssignmentConflict:
                        return None
                with ThreadPoolExecutor(max_workers=2) as pool:
                    results = list(pool.map(attempt, range(2)))
                self.assertEqual(sum(result is not None for result in results), 1)
                self.assertEqual(repo.current()[0]["version"], 1)
                self.assertEqual(len(repo.events()), 1)
                self.assertEqual(len(client.items), 3)

    def test_timeout_exhaustion_returns_503(self):
        self.client.failures.extend(["timeout"] * 3)
        repo = DynamoDBRepository(self.client, "test", max_attempts=3, sleep=lambda _: None)
        with patch("app.get_repository", return_value=repo):
            response = lambda_handler({"path": "/api/assignments", "httpMethod": "POST",
                                       "body": json.dumps({"asset_id": "FLS-NI-001", "assignee": "A",
                                                           "request_id": "one", "expected_version": 0})})
        self.assertEqual(response["statusCode"], 503)
        self.assertEqual(json.loads(response["body"]), {"error": "Assignment storage unavailable"})
        self.assertEqual(self.client.items, {})
        self.assertEqual(len(self.client.transactions), 3)
        self.assertEqual(len({tx["ClientRequestToken"] for tx in self.client.transactions}), 1)

    def test_equal_timestamp_order_across_pages(self):
        fixed = datetime(2026, 1, 1, tzinfo=timezone.utc)
        with patch("dynamodb_repository.datetime", wraps=datetime) as clock:
            clock.now.return_value = fixed
            self.repo.assign("asset-a", "A", "r1")
            self.repo.assign("asset-b", "B", "r2")
            self.repo.assign("asset-b", "C", "r3")
            self.repo.assign("asset-c", "D", "r4")
        with patch.object(self.client, "query", wraps=self.client.query) as query:
            events = self.repo.events()
        self.assertEqual([(e["asset_id"], e["version"]) for e in events],
                         [("asset-c", 1), ("asset-b", 2), ("asset-b", 1), ("asset-a", 1)])
        self.assertGreater(query.call_count, 1)
        self.assertIn("ExclusiveStartKey", query.call_args_list[1].kwargs)


class SelectionTests(unittest.TestCase):
    def test_default_and_explicit_selection(self):
        with patch("app.os.environ", {}):
            self.assertIsInstance(get_repository(), SQLiteRepository)
        with patch.dict(os.environ, {"FOGLINE_STORAGE": "sqlite"}):
            self.assertIsInstance(get_repository(), SQLiteRepository)
        with patch.dict(os.environ, {"FOGLINE_STORAGE": "dynamodb"}), \
             patch("dynamodb_repository.create_repository", return_value="hosted"), \
             patch("app.database_path", side_effect=AssertionError("SQLite must not be selected")):
            self.assertEqual(get_repository(), "hosted")
        with patch.dict(os.environ, {"FOGLINE_STORAGE": "invalid"}):
            with self.assertRaises(StorageUnavailable):
                get_repository()

    def test_hosted_failure_never_selects_sqlite(self):
        with patch.dict(os.environ, {"FOGLINE_STORAGE": "dynamodb"}), \
             patch("dynamodb_repository.create_repository", side_effect=StorageUnavailable()), \
             patch("app.database_path", side_effect=AssertionError("Unexpected SQLite fallback")):
            with self.assertRaises(StorageUnavailable):
                get_repository()

    def test_missing_hosted_configuration_returns_503_without_sqlite(self):
        with patch("app.os.environ", {"FOGLINE_STORAGE": "dynamodb", "FOGLINE_DYNAMODB_TABLE": ""}), \
             patch("app.database_path", side_effect=AssertionError("SQLite must not be selected")), \
             patch("app.SQLiteRepository", side_effect=AssertionError("SQLite must not be opened")):
            responses = [
                lambda_handler({"path": "/api/dashboard", "queryStringParameters": {"mode": "synthetic"}}),
                lambda_handler({"path": "/api/assignments", "httpMethod": "POST",
                                "body": json.dumps({"asset_id": "FLS-NI-001", "assignee": "A"})}),
            ]
        for response in responses:
            self.assertEqual(response["statusCode"], 503)
            self.assertEqual(json.loads(response["body"]), {"error": "Assignment storage unavailable"})


if __name__ == "__main__":
    unittest.main()
