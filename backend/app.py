"""Lambda-compatible API and domain logic for FogLine Sentinel."""
from __future__ import annotations

import json
import os
import math
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import unquote, urlencode
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError
from zoneinfo import ZoneInfo
if __package__:
    from .persistence import AssignmentConflict, AssignmentRepository, StorageUnavailable, SQLiteRepository, database_path
else:
    from persistence import AssignmentConflict, AssignmentRepository, StorageUnavailable, SQLiteRepository, database_path

WEIGHTS = {"moisture": .35, "pollution": .25, "vulnerability": .15, "degradation": .15, "consequence": .10}
CATEGORIES = [(25, "Low"), (50, "Medium"), (75, "High"), (101, "Critical")]
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
REGION_TIMEZONE = "Asia/Kolkata"
LIVE_TIMEOUT_SECONDS = 4
STALE_AFTER = timedelta(hours=3)
MOISTURE_MAPPING = "demo_relative_humidity_percent_identity_v1"

class InvalidModelTimestamp(ValueError):
    """The provider did not supply a usable model timestamp."""


def moisture_component(source: dict[str, Any], asset_id: str, scenario: str, now: datetime) -> tuple[float, dict[str, Any]]:
    """Demo-only identity proxy. Never use unvalidated or aggregate humidity."""
    fallback = 55 if scenario == "elevated-risk" else 38
    reason = None
    location = None
    observed_at = None
    if source.get("provenance") != "model_estimate" or source.get("status") != "available":
        reason = "provider_unavailable" if source.get("provenance") == "synthetic_fallback" else "synthetic_scenario"
    else:
        location = next((item for item in source.get("locations", []) if item.get("asset_id") == asset_id), None)
        if location is None:
            reason = source.get("location_issues", {}).get(asset_id, "missing_location")
        else:
            observed_at = location.get("observed_at")
            try:
                timestamp = datetime.fromisoformat(observed_at)
                if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                    reason = "invalid_timestamp"
                elif timestamp > now:
                    reason = "future_timestamp"
                elif now - timestamp > STALE_AFTER:
                    reason = "stale_timestamp"
            except (TypeError, ValueError):
                reason = "invalid_timestamp"
            if reason is None:
                humidity = (location.get("values") or {}).get("relative_humidity_pct")
                if humidity is None:
                    issue = location.get("field_issues", {}).get("relative_humidity_pct")
                    reason = "invalid_humidity" if issue == "invalid" else "missing_humidity"
                elif not isinstance(humidity, dict) or humidity.get("unit") != "%":
                    reason = "invalid_humidity"
                else:
                    value = humidity.get("value")
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100 or not math.isfinite(value):
                        reason = "invalid_humidity"
                    else:
                        return float(value), {
                            "provenance": "model_estimate", "source": source.get("provider"),
                            "quality": ["fresh"], "observed_at": observed_at,
                            "retrieved_at": source.get("retrieved_at"), "mapping": MOISTURE_MAPPING,
                            "input": "relative_humidity_pct", "input_value": value, "input_unit": "%",
                        }
    return float(fallback), {
        "provenance": "synthetic", "source": "Deterministic demo scenario",
        "quality": ["scenario_value"] if reason == "synthetic_scenario" else ["fallback"],
        "fallback_reason": reason, "observed_at": observed_at,
        "retrieved_at": source.get("retrieved_at"), "mapping": "scenario_fixed",
    }


def score_risk(components: dict[str, float]) -> dict[str, Any]:
    if set(components) != set(WEIGHTS):
        raise ValueError("Components must be moisture, pollution, vulnerability, degradation, and consequence")
    normalized: dict[str, float] = {}
    for name, value in components.items():
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 100:
            raise ValueError(f"{name} must be a number from 0 to 100")
        normalized[name] = float(value)
    value = round(sum(normalized[k] * WEIGHTS[k] for k in WEIGHTS), 2)
    category = next(label for ceiling, label in CATEGORIES if value < ceiling)
    factors = sorted(({"factor": k, "score": v, "weight": WEIGHTS[k], "contribution": round(v * WEIGHTS[k], 2)} for k, v in normalized.items()), key=lambda x: x["contribution"], reverse=True)
    return {"score": value, "category": category, "components": normalized, "factors": factors}


class ScenarioProvider:
    """Deterministic demo data; scenarios are explicitly synthetic."""
    def __init__(self, scenario: str = "normal"):
        if scenario not in {"normal", "elevated-risk", "unavailable"}:
            raise ValueError("Unknown scenario")
        self.scenario = scenario

    def read(self, now: datetime) -> dict[str, Any]:
        if self.scenario == "unavailable":
            return {"provider": "Deterministic demo scenario", "status": "unavailable", "provenance": "synthetic", "observed_at": None, "quality": ["missing", "fallback"], "values": {}}
        # Fixed reference time makes synthetic fixtures repeatable; the UI labels them as scenarios.
        stale = self.scenario == "elevated-risk"
        observed = now - timedelta(hours=4 if stale else 1)
        return {"provider": "Deterministic demo scenario", "status": "available", "provenance": "synthetic", "observed_at": observed.isoformat(), "quality": (["stale"] if stale else []), "values": {"temperature_c": {"value": 34 if stale else 27, "unit": "°C"}, "relative_humidity_pct": {"value": 82 if stale else 58, "unit": "%"}, "wind_kmh": {"value": 18 if stale else 11, "unit": "km/h"}, "pm2_5_ug_m3": {"value": 115 if stale else 46, "unit": "µg/m³"}}}


ASSETS = [
    {"id":"FLS-NI-001","name":"Yamuna Crossing 132 kV","district":"Sonipat, Haryana","lat":28.99,"lon":77.02,"type":"Lattice tower","vulnerability":62,"degradation":54,"consequence":78,"maintenance":[{"date":"2026-10-18","note":"Simulated insulator visual inspection"}]},
    {"id":"FLS-NI-002","name":"Karnal Feeder Tower 44","district":"Karnal, Haryana","lat":29.69,"lon":76.99,"type":"Lattice tower","vulnerability":44,"degradation":37,"consequence":64,"maintenance":[{"date":"2026-09-04","note":"Simulated hardware tightening record"}]},
    {"id":"FLS-NI-003","name":"Ghaziabad East Gantry","district":"Ghaziabad, Uttar Pradesh","lat":28.67,"lon":77.44,"type":"Substation gantry","vulnerability":71,"degradation":69,"consequence":88,"maintenance":[{"date":"2026-11-02","note":"Simulated corrosion observation"}]},
    {"id":"FLS-NI-004","name":"Rohtak Spur Tower 19","district":"Rohtak, Haryana","lat":28.90,"lon":76.61,"type":"Lattice tower","vulnerability":33,"degradation":28,"consequence":51,"maintenance":[]},
]


class OpenMeteoProvider:
    """Fetch model-derived weather for each existing demo asset coordinate."""
    def __init__(self, opener=None, timeout: int = LIVE_TIMEOUT_SECONDS):
        # Resolve at construction time so tests can safely inject/mock the HTTP client.
        self.opener, self.timeout = opener or urlopen, timeout

    def _fetch(self, asset: dict[str, Any]) -> dict[str, Any]:
        params = urlencode({"latitude": asset["lat"], "longitude": asset["lon"], "current": "temperature_2m,relative_humidity_2m,wind_speed_10m", "temperature_unit": "celsius", "wind_speed_unit": "kmh", "timezone": REGION_TIMEZONE})
        request = Request(f"{OPEN_METEO_URL}?{params}", headers={"Accept": "application/json", "User-Agent": "FogLineSentinelDemo/0.1"})
        with self.opener(request, timeout=self.timeout) as response:
            if getattr(response, "status", 200) != 200:
                raise ValueError("Provider returned a non-success status")
            payload = json.loads(response.read().decode("utf-8"))
        current = payload.get("current")
        units = payload.get("current_units")
        if not isinstance(current, dict) or not isinstance(units, dict):
            raise ValueError("Provider response is missing current weather fields")
        if not isinstance(current.get("time"), str):
            raise InvalidModelTimestamp("Provider response is missing a model timestamp")
        try:
            observed = datetime.fromisoformat(current["time"])
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=ZoneInfo(REGION_TIMEZONE))
        except ValueError as exc:
            raise InvalidModelTimestamp("Provider returned an invalid model timestamp") from exc
        fields = {"temperature_c": ("temperature_2m", "°C", -90, 65), "relative_humidity_pct": ("relative_humidity_2m", "%", 0, 100), "wind_kmh": ("wind_speed_10m", "km/h", 0, 400)}
        values: dict[str, Any] = {}
        field_issues: dict[str, str] = {}
        for output, (key, unit, minimum, maximum) in fields.items():
            value = current.get(key)
            if isinstance(value, bool) or not isinstance(value, (float, int)) or not minimum <= value <= maximum or not math.isfinite(value):
                values[output] = None
                field_issues[output] = "missing" if value is None else "invalid"
            elif units.get(key) != unit and output == "relative_humidity_pct":
                values[output] = None
                field_issues[output] = "invalid"
            elif units.get(key) != unit:
                raise ValueError(f"Provider response is missing units for {key}")
            else:
                values[output] = {"value": value, "unit": unit}
        return {"asset_id": asset["id"], "asset_name": asset["name"], "latitude": asset["lat"], "longitude": asset["lon"], "observed_at": observed.isoformat(), "values": values, "field_issues": field_issues}

    def read(self, now: datetime) -> dict[str, Any]:
        retrieved_at = now.astimezone(timezone.utc).isoformat()
        locations, failures, location_issues = [], [], {}
        for asset in ASSETS:
            try:
                locations.append(self._fetch(asset))
            except (URLError, HTTPError, TimeoutError, OSError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as exc:
                failures.append(f"{asset['id']}: {type(exc).__name__}")
                if isinstance(exc, InvalidModelTimestamp):
                    location_issues[asset["id"]] = "invalid_timestamp"
        valid = [location for location in locations if any(v is not None for v in location["values"].values())]
        quality: list[str] = []
        for field in ("temperature_c", "relative_humidity_pct", "wind_kmh"):
            issues = {loc.get("field_issues", {}).get(field) for loc in locations}
            for issue in ("missing", "invalid"):
                if issue in issues:
                    quality.append(f"{issue}_{field}")
        timestamps = [datetime.fromisoformat(loc["observed_at"]) for loc in valid]
        if len(valid) != len(ASSETS):
            quality.append("partial" if valid else "missing")
        if timestamps and any(now.astimezone(timezone.utc) - ts.astimezone(timezone.utc) > STALE_AFTER for ts in timestamps):
            quality.append("stale")
        if timestamps and any(ts.astimezone(timezone.utc) > now.astimezone(timezone.utc) + timedelta(minutes=15) for ts in timestamps):
            quality.append("future_timestamp")
        # UI summary is a mean of the available per-asset model estimates; detail preserves each coordinate.
        summary: dict[str, Any] = {}
        for field in ("temperature_c", "relative_humidity_pct", "wind_kmh"):
            entries = [loc["values"][field] for loc in valid if loc["values"][field] is not None]
            if entries:
                summary[field] = {"value": round(sum(e["value"] for e in entries) / len(entries), 1), "unit": entries[0]["unit"]}
            else:
                summary[field] = None
        result = {"provider": "Open-Meteo Forecast API", "status": "available" if valid else "unavailable", "provenance": "model_estimate" if valid else "unavailable", "observation_kind": "weather model estimate; not a direct sensor observation", "observed_at": max(timestamps).isoformat() if timestamps else None, "retrieved_at": retrieved_at, "timezone": REGION_TIMEZONE, "quality": quality, "values": summary, "locations": locations, "pollution": {"status": "not_requested", "provenance": "unavailable", "values": {"pm2_5_ug_m3": None}}}
        if failures:
            result["provider_errors"] = failures
        if location_issues:
            result["location_issues"] = location_issues
        return result


def dashboard(scenario: str = "normal", now: datetime | None = None, assignments: list[dict[str, Any]] | None = None, mode: str = "synthetic", provider: OpenMeteoProvider | None = None, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    if mode == "live":
        live = (provider or OpenMeteoProvider()).read(now)
        source = live if live["status"] == "available" else ScenarioProvider(scenario).read(now)
        source["retrieved_at"] = live["retrieved_at"]
        if live["status"] != "available":
            source.update({
                "provider": "Deterministic demo scenario",
                "provenance": "synthetic_fallback",
                "attempted_provider": live["provider"],
                "provider_status": live["status"],
                "fallback_source": "Deterministic demo scenario",
                "fallback_reason": "Open-Meteo did not return usable weather data",
                "attempted_source": live,
            })
    elif mode == "synthetic":
        source = ScenarioProvider(scenario).read(now)
        source["retrieved_at"] = now.isoformat()
    else:
        raise ValueError("mode must be live or synthetic")
    if source["provenance"] in {"model_estimate", "synthetic_fallback"}:
        source["quality"] = list(source.get("quality", []))
        if source["provenance"] == "synthetic_fallback":
            for flag in ("provider_unavailable", "fallback"):
                if flag not in source["quality"]:
                    source["quality"].append(flag)
    v = source["values"]
    assets = []
    for asset in ASSETS:
        moisture, moisture_metadata = moisture_component(source, asset["id"], scenario, now)
        pollution = 72 if scenario == "elevated-risk" else 34
        components = {"moisture": moisture, "pollution": pollution, "vulnerability": asset["vulnerability"], "degradation": asset["degradation"], "consequence": asset["consequence"]}
        risk = score_risk(components)
        risk["component_metadata"] = {
            "moisture": moisture_metadata,
            "pollution": {"provenance": "synthetic", "source": "Deterministic demo scenario",
                          "quality": ["scenario_value"], "mapping": "scenario_fixed", "scenario": scenario},
            **{name: {"provenance": "synthetic", "source": "Illustrative asset record",
                      "quality": ["demo_asset"], "mapping": "asset_fixed"}
               for name in ("vulnerability", "degradation", "consequence")},
        }
        current = next((a for a in reversed(assignments or []) if a["asset_id"] == asset["id"]), None)
        assets.append({**asset, "risk": risk, "assigned_to": current["assignee"] if current else None,
                       "assignment_version": current.get("version", 0) if current else 0})
    assets.sort(key=lambda a: a["risk"]["score"], reverse=True)
    alerts = [{"id": f"ALT-{a['id']}", "asset_id": a["id"], "category": a["risk"]["category"], "score": a["risk"]["score"], "message": f"{a['risk']['category']} inspection priority: {a['name']}"} for a in assets if a["risk"]["category"] in {"High", "Critical"}]
    return {"region": "Northern India demonstration · Haryana & western Uttar Pradesh", "scenario": scenario, "data_mode": mode, "generated_at": now.isoformat(), "assets": assets, "worklist": assets, "source": source, "alerts": alerts, "events": events if events is not None else list(reversed((assignments or [])[-20:])), "risk_model": {"formula":"R = 0.35M + 0.25P + 0.15Va + 0.15D + 0.10C", "moisture_mapping": MOISTURE_MAPPING, "limitations":"Unvalidated demo humidity proxy and synthetic asset/pollution factors. Scores do not establish flashover probability and are not a basis for automatic grid control."}, "weather": v}


def get_repository() -> AssignmentRepository:
    storage = os.environ.get("FOGLINE_STORAGE", "sqlite")
    if storage == "sqlite":
        return SQLiteRepository(database_path())
    if storage == "dynamodb":
        if __package__:
            from .dynamodb_repository import create_repository
        else:
            from dynamodb_repository import create_repository
        return create_repository()
    raise StorageUnavailable("Invalid assignment storage configuration")


def _handle_request(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = event.get("httpMethod", "GET")
    path = event.get("path", "/api/dashboard")
    query = event.get("queryStringParameters") or {}
    scenario = query.get("scenario", os.environ.get("FOGLINE_SCENARIO", "normal"))
    mode = query.get("mode", os.environ.get("FOGLINE_DATA_MODE", "synthetic"))
    status, body = 200, {}
    if path == "/api/dashboard" and method == "GET":
        repository = get_repository()
        body = dashboard(scenario, assignments=repository.current(), mode=mode, events=repository.events())
    elif path == "/api/events" and method == "GET":
        body = {"events": get_repository().events()}
    elif path.startswith("/api/assets/") and method == "GET":
        asset_id = unquote(path.rsplit("/", 1)[-1])
        found = next((a for a in dashboard(scenario, assignments=get_repository().current(), mode=mode)["assets"] if a["id"] == asset_id), None)
        status, body = (200, found) if found else (404, {"error": "Asset not found"})
    elif path == "/api/assignments" and method == "POST":
        try:
            payload = json.loads(event.get("body") or "{}")
            if not isinstance(payload, dict) or not isinstance(payload.get("assignee", ""), str):
                raise ValueError("A valid asset_id and non-empty assignee are required")
            asset_id, assignee = payload.get("asset_id"), payload.get("assignee", "").strip()
            if not isinstance(asset_id, str):
                raise ValueError("A valid asset_id and non-empty assignee are required")
            if asset_id not in {a["id"] for a in ASSETS} or not assignee:
                raise ValueError("A valid asset_id and non-empty assignee are required")
            if len(assignee) > 80:
                raise ValueError("assignee must be at most 80 characters")
            request_id = payload.get("request_id", str(uuid.uuid4()))
            version = payload.get("expected_version")
            if not isinstance(request_id, str) or not request_id.strip() or len(request_id) > 128:
                raise ValueError("request_id must be a nonempty string of at most 128 characters")
            if version is not None and (type(version) is not int or version < 0):
                raise ValueError("expected_version must be a nonnegative integer")
            record, duplicate = get_repository().assign(asset_id, assignee, request_id, version)
            status, body = (200 if duplicate else 201), record
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            status, body = 400, {"error": str(exc)}
    else:
        status, body = 404, {"error": "Route not found"}
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}, "body": json.dumps(body)}



def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    try:
        return _handle_request(event, context)
    except AssignmentConflict as exc:
        status, message = 409, str(exc)
    except StorageUnavailable:
        status, message = 503, "Assignment storage unavailable"
    return {"statusCode": status, "headers": {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"error": message})}
