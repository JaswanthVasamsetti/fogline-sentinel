"""DynamoDB adapter for the assignment contract. The client is injected."""
from datetime import datetime, timezone
import json
import os
import random
import time
import uuid

try:
    from botocore.exceptions import ConnectionError as SDKConnectionError, HTTPClientError
    SDK_TRANSPORT_ERRORS = (SDKConnectionError, HTTPClientError)
except ImportError:
    SDK_TRANSPORT_ERRORS = ()

if __package__:
    from .persistence import AssignmentConflict, StorageUnavailable
else:
    from persistence import AssignmentConflict, StorageUnavailable


def string(value):
    return {"S": value}


def error_code(exc):
    response = getattr(exc, "response", {})
    error = response.get("Error") if isinstance(response, dict) else None
    code = error.get("Code", "") if isinstance(error, dict) else ""
    return code if isinstance(code, str) else ""


def cancellation_kind(exc):
    """Classify the SDK's top-level CancellationReasons in transaction item order."""
    reasons = getattr(exc, "response", {}).get("CancellationReasons")
    if not isinstance(reasons, list) or len(reasons) != 3:
        return "unknown"
    codes = [reason.get("Code") if isinstance(reason, dict) else None for reason in reasons]
    if any(not isinstance(code, str) or code not in {"None", "ConditionalCheckFailed", "TransactionConflict",
                        "ProvisionedThroughputExceeded", "ThrottlingError",
                        "ValidationError", "ItemCollectionSizeLimitExceeded"} for code in codes):
        return "unknown"
    if any(code in {"ValidationError", "ItemCollectionSizeLimitExceeded"} for code in codes):
        return "permanent"
    if codes[1] == "ConditionalCheckFailed":
        return "permanent"  # An event-key collision is not a version conflict.
    if "ConditionalCheckFailed" in codes:
        return "conditional"
    if any(code in {"TransactionConflict", "ProvisionedThroughputExceeded", "ThrottlingError"} for code in codes):
        return "retry"
    return "unknown"


def failure_kind(exc):
    code = error_code(exc)
    if code == "TransactionCanceledException":
        return cancellation_kind(exc)
    if code in {"InternalServerError", "ServiceUnavailable", "TransactionInProgressException",
                "TransactionConflictException", "ProvisionedThroughputExceededException",
                "ThrottlingException", "RequestLimitExceeded"}:
        return "uncertain_retry"
    if isinstance(exc, (TimeoutError, OSError) + SDK_TRANSPORT_ERRORS):
        return "uncertain_retry"
    return "permanent" if code else "unknown"


class DynamoDBRepository:
    """Use a low-level DynamoDB client; construction never contacts the service."""

    def __init__(self, client, table_name, max_attempts=3, retry_seconds=2.0,
                 clock=time.monotonic, sleep=time.sleep):
        if not table_name or max_attempts < 1 or retry_seconds <= 0:
            raise StorageUnavailable("Invalid assignment storage configuration")
        self.client, self.table = client, table_name
        self.max_attempts, self.retry_seconds = max_attempts, retry_seconds
        self.clock, self.sleep = clock, sleep

    def _key(self, pk, sk):
        return {"PK": string(pk), "SK": string(sk)}

    def _remaining(self, deadline):
        remaining = deadline - self.clock()
        if remaining <= 0:
            raise StorageUnavailable("Assignment storage unavailable")
        return remaining

    def _get(self, pk, sk, deadline=None):
        if deadline is not None:
            self._remaining(deadline)
        try:
            return self.client.get_item(TableName=self.table, Key=self._key(pk, sk),
                                        ConsistentRead=True).get("Item")
        except Exception as exc:
            raise StorageUnavailable("Assignment storage unavailable") from exc

    def _request(self, request_id, payload, deadline):
        item = self._get("REQUEST#" + request_id, "RESULT", deadline)
        if item is None:
            return None
        try:
            stored_payload = item["payload"]["S"]
            encoded = item["result"]["S"]
            if not isinstance(stored_payload, str) or not isinstance(encoded, str):
                raise ValueError()
            parts = json.loads(stored_payload)
            result = self._result(encoded)
            if (not isinstance(parts, list) or len(parts) != 3
                    or not all(isinstance(value, str) and value for value in parts[:2])
                    or (parts[2] is not None and (type(parts[2]) is not int or parts[2] < 0))
                    or result["request_id"] != request_id
                    or [result["asset_id"], result["assignee"]] != parts[:2]
                    or (parts[2] is not None and result["version"] != parts[2] + 1)
                    or json.dumps(parts, separators=(",", ":")) != stored_payload):
                raise ValueError()
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise StorageUnavailable("Assignment storage unavailable") from None
        if stored_payload != payload:
            raise AssignmentConflict("Request ID was already used for different content")
        return result

    @staticmethod
    def _timestamp(value):
        if not isinstance(value, str):
            raise ValueError()
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError()

    @classmethod
    def _result(cls, encoded):
        """Decode the shared event/request result schema."""
        try:
            if not isinstance(encoded, str):
                raise ValueError()
            result = json.loads(encoded)
            if (not isinstance(result, dict)
                    or not all(isinstance(result.get(key), str) and result[key] for key in
                               ("asset_id", "assignee", "created_at", "type", "request_id", "event_id"))
                    or type(result.get("version")) is not int or result["version"] < 1
                    or result.get("simulated") is not True
                    or "previous_assignee" not in result
                    or (result["previous_assignee"] is not None
                        and not isinstance(result["previous_assignee"], str))
                    or (result["version"] == 1 and
                        (result["type"] != "inspection_assigned" or result["previous_assignee"] is not None))
                    or (result["version"] > 1 and
                        (result["type"] != "inspection_reassigned" or not result["previous_assignee"]))):
                raise ValueError()
            cls._timestamp(result["created_at"])
            return result
        except (KeyError, TypeError, ValueError, OverflowError, RecursionError):
            raise StorageUnavailable("Assignment storage unavailable") from None

    def assign(self, asset_id, assignee, request_id, expected_version=None):
        payload = json.dumps([asset_id, assignee, expected_version], separators=(",", ":"))
        deadline = self.clock() + self.retry_seconds
        transaction = None
        last_kind = None
        for attempt in range(self.max_attempts):
            previous = self._request(request_id, payload, deadline)
            if previous is not None:
                return previous, True
            if transaction is None:
                key = self._key("ASSIGNMENTS", "ASSET#" + asset_id)
                current = self._get("ASSIGNMENTS", "ASSET#" + asset_id, deadline)
                version = self._assignment_record(current)["version"] if current is not None else 0
                if expected_version is not None and expected_version != version:
                    previous = self._request(request_id, payload, deadline)
                    if previous is not None:
                        return previous, True
                    raise AssignmentConflict("Assignment version has changed")
                timestamp = datetime.now(timezone.utc).isoformat(timespec="microseconds")
                result = {"asset_id": asset_id, "assignee": assignee, "created_at": timestamp,
                          "type": "inspection_reassigned" if current else "inspection_assigned",
                          "simulated": True, "request_id": request_id, "event_id": str(uuid.uuid4()),
                          "version": version + 1,
                          "previous_assignee": current["assignee"]["S"] if current else None}
                assignment = {**key, "asset_id": string(asset_id), "assignee": string(assignee),
                              "version": {"N": str(version + 1)},
                              "created_at": current["created_at"] if current else string(timestamp),
                              "updated_at": string(timestamp)}
                event_key = self._key("EVENTS", f"{timestamp}#{asset_id}#{version + 1:038d}#{result['event_id']}")
                encoded = json.dumps(result, sort_keys=True)
                event = {**event_key, "record": string(encoded)}
                request = {**self._key("REQUEST#" + request_id, "RESULT"),
                           "payload": string(payload), "result": string(encoded)}
                put = {"TableName": self.table, "Item": assignment}
                if current:
                    put.update(ConditionExpression="#v = :v", ExpressionAttributeNames={"#v": "version"},
                               ExpressionAttributeValues={":v": {"N": str(version)}})
                else:
                    put["ConditionExpression"] = "attribute_not_exists(PK)"
                transaction = {"ClientRequestToken": str(uuid.uuid4()), "TransactItems": [
                    {"Put": put},
                    {"Put": {"TableName": self.table, "Item": event, "ConditionExpression": "attribute_not_exists(PK)"}},
                    {"Put": {"TableName": self.table, "Item": request, "ConditionExpression": "attribute_not_exists(PK)"}},
                ]}
            self._remaining(deadline)
            try:
                self.client.transact_write_items(**transaction)
                return result, False
            except Exception as exc:
                last_kind = failure_kind(exc)
                if last_kind in {"conditional", "retry"}:
                    # A canceled transaction did not commit. Re-read before rebuilding.
                    transaction = None
                elif last_kind not in {"uncertain_retry"}:
                    # Resolve any earlier uncertain attempt before reporting failure.
                    break
                # An uncertain attempt retains its exact parameters and token.
                if attempt + 1 >= self.max_attempts:
                    break
                remaining = self._remaining(deadline)
                self.sleep(min(random.uniform(0.005, 0.025), remaining))
        previous = self._request(request_id, payload, deadline)
        if previous is not None:
            return previous, True
        if last_kind == "conditional" and expected_version is not None:
            current = self._get("ASSIGNMENTS", "ASSET#" + asset_id, deadline)
            version = self._assignment_record(current)["version"] if current is not None else 0
            if expected_version != version:
                previous = self._request(request_id, payload, deadline)
                if previous is not None:
                    return previous, True
                raise AssignmentConflict("Assignment version has changed")
        raise StorageUnavailable("Assignment storage unavailable")

    @staticmethod
    def _version(current):
        if current is None:
            return 0
        try:
            number = current["version"]["N"]
            if not isinstance(number, str) or not number.isascii() or not number.isdecimal():
                raise ValueError()
            version = int(number)
            if version < 1 or not all(isinstance(current[field]["S"], str) and current[field]["S"]
                                      for field in ("assignee", "created_at", "updated_at", "asset_id")):
                raise ValueError()
            return version
        except (KeyError, TypeError, ValueError, OverflowError):
            raise StorageUnavailable("Assignment storage unavailable") from None

    def _query(self, pk, forward, limit=None):
        items, cursor = [], None
        if limit == 0:
            return items
        while True:
            args = {"TableName": self.table, "KeyConditionExpression": "PK = :pk",
                    "ExpressionAttributeValues": {":pk": string(pk)}, "ConsistentRead": True,
                    "ScanIndexForward": forward}
            if cursor:
                args["ExclusiveStartKey"] = cursor
            if limit is not None and limit > 0:
                args["Limit"] = limit - len(items)
            try:
                page = self.client.query(**args)
            except Exception as exc:
                raise StorageUnavailable("Assignment storage unavailable") from exc
            if (not isinstance(page, dict) or not isinstance(page.get("Items"), list)
                    or (page.get("LastEvaluatedKey") is not None
                        and not isinstance(page["LastEvaluatedKey"], dict))):
                raise StorageUnavailable("Assignment storage unavailable")
            items.extend(page.get("Items", []))
            next_cursor = page.get("LastEvaluatedKey")
            if next_cursor and next_cursor == cursor:
                raise StorageUnavailable("Assignment storage unavailable")
            cursor = next_cursor
            if not cursor or (limit is not None and limit > 0 and len(items) >= limit):
                return items

    def current(self):
        return [self._assignment_record(item) for item in self._query("ASSIGNMENTS", True)]

    def _assignment_record(self, item):
        try:
            version = self._version(item)
            record = {field: item[field]["S"] for field in ("asset_id", "assignee", "created_at", "updated_at")}
            if item["PK"]["S"] != "ASSIGNMENTS" or item["SK"]["S"] != "ASSET#" + record["asset_id"]:
                raise ValueError()
            self._timestamp(record["created_at"])
            self._timestamp(record["updated_at"])
            return {**record, "version": version}
        except (KeyError, TypeError, ValueError, OverflowError):
            raise StorageUnavailable("Assignment storage unavailable") from None

    def _event_record(self, item):
        try:
            if item["PK"]["S"] != "EVENTS" or not isinstance(item["SK"]["S"], str) or not item["SK"]["S"]:
                raise ValueError()
            result = self._result(item["record"]["S"])
            key = (f"{result['created_at']}#{result['asset_id']}#"
                   f"{result['version']:038d}#{result['event_id']}")
            if item["SK"]["S"] != key:
                raise ValueError()
            return result
        except (KeyError, TypeError, ValueError, OverflowError):
            raise StorageUnavailable("Assignment storage unavailable") from None

    def events(self, limit=20):
        return [self._event_record(item) for item in self._query("EVENTS", False, limit)]


def create_repository():
    """Construct the hosted client only when explicitly selected."""
    table = os.environ.get("FOGLINE_DYNAMODB_TABLE", "")
    try:
        attempts = int(os.environ.get("FOGLINE_STORAGE_ATTEMPTS", "3"))
        seconds = float(os.environ.get("FOGLINE_STORAGE_RETRY_SECONDS", "2"))
        if not table or not 1 <= attempts <= 10 or not 0 < seconds <= 30:
            raise ValueError("Invalid configuration")
        import boto3
        from botocore.config import Config

        client = boto3.client("dynamodb", config=Config(
            connect_timeout=min(0.5, seconds / 3), read_timeout=min(0.5, seconds / 3),
            retries={"total_max_attempts": 1},
        ))
    except Exception as exc:
        raise StorageUnavailable("Assignment storage unavailable") from exc
    return DynamoDBRepository(client, table, attempts, seconds)
