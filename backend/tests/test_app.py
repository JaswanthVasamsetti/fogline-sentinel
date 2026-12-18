import json
import sys
import threading
import unittest
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from http.server import HTTPServer
from urllib.error import URLError, HTTPError
from urllib.request import urlopen as http_get
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ASSETS, OpenMeteoProvider, dashboard, lambda_handler, score_risk
from persistence import SQLiteRepository
from local_server import Handler

def setUpModule():
    global test_directory, repository_patch
    test_directory = tempfile.TemporaryDirectory()
    repository = SQLiteRepository(Path(test_directory.name) / "test.sqlite3")
    repository_patch = patch("app.get_repository", return_value=repository)
    repository_patch.start()

def tearDownModule():
    repository_patch.stop()
    test_directory.cleanup()

class FakeResponse:
    status = 200
    def __init__(self, payload): self.payload = payload
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self): return json.dumps(self.payload).encode()

def weather_payload(**overrides):
    current = {"time":"2026-12-17T17:00", "temperature_2m":25.0, "relative_humidity_2m":60, "wind_speed_10m":12}
    current.update(overrides)
    return {"current":current,"current_units":{"temperature_2m":"°C","relative_humidity_2m":"%","wind_speed_10m":"km/h"}}

class ProviderTests(unittest.TestCase):
    def test_actual_http_route_query_modes_with_mocked_provider(self):
        live={"provider":"Open-Meteo Forecast API","status":"available","provenance":"model_estimate","observation_kind":"weather model estimate","observed_at":"2026-12-17T17:00:00+05:30","retrieved_at":"2026-12-17T11:35:00+00:00","timezone":"Asia/Kolkata","quality":[],"values":{"temperature_c":{"value":25,"unit":"°C"},"relative_humidity_pct":{"value":60,"unit":"%"},"wind_kmh":{"value":12,"unit":"km/h"}},"locations":[],"pollution":{"status":"not_requested"}}
        failed={"provider":"Open-Meteo Forecast API","status":"unavailable","provenance":"unavailable","observed_at":None,"retrieved_at":"2026-12-17T11:35:00+00:00","quality":["missing"],"values":{"temperature_c":None,"relative_humidity_pct":None,"wind_kmh":None},"locations":[],"provider_errors":["URLError"]}
        server=HTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        base=f"http://127.0.0.1:{server.server_port}/api/dashboard"
        try:
            with patch("app.OpenMeteoProvider") as provider_class:
                synthetic=json.loads(http_get(base+"?mode=synthetic&scenario=normal").read())
                provider_class.assert_not_called()
                provider_class.return_value.read.return_value=live
                model=json.loads(http_get(base+"?mode=live&scenario=normal").read())
                provider_class.assert_called_once_with()
                provider_class.reset_mock(); provider_class.return_value.read.return_value=failed
                fallback=json.loads(http_get(base+"?mode=live&scenario=normal").read())
                provider_class.assert_called_once_with()
        finally:
            server.shutdown(); server.server_close(); thread.join(timeout=2)
        self.assertEqual(synthetic["source"]["provenance"],"synthetic")
        self.assertEqual(synthetic["source"]["quality"],[])
        self.assertEqual(model["source"]["provenance"],"model_estimate")
        self.assertEqual(model["source"]["provider"],"Open-Meteo Forecast API")
        self.assertEqual(fallback["source"]["provenance"],"synthetic_fallback")
        self.assertIn("provider_unavailable",fallback["source"]["quality"])
        self.assertIn("fallback",fallback["source"]["quality"])
        self.assertEqual(fallback["source"]["attempted_provider"],"Open-Meteo Forecast API")

    def test_modes_are_distinct_at_api_route(self):
        from unittest.mock import Mock
        live_result = {"provider":"Open-Meteo Forecast API","status":"available","provenance":"model_estimate","observation_kind":"weather model estimate","observed_at":"2026-12-17T17:00:00+05:30","retrieved_at":"2026-12-17T11:35:00+00:00","timezone":"Asia/Kolkata","quality":[],"values":{"temperature_c":{"value":25,"unit":"°C"},"relative_humidity_pct":{"value":60,"unit":"%"},"wind_kmh":{"value":12,"unit":"km/h"}},"locations":[],"pollution":{"status":"not_requested","provenance":"unavailable"}}
        with patch("app.OpenMeteoProvider") as provider_class:
            provider_class.return_value.read.return_value = live_result
            synthetic = json.loads(lambda_handler({"path":"/api/dashboard","httpMethod":"GET","queryStringParameters":{"mode":"synthetic","scenario":"normal"}})["body"])
            provider_class.assert_not_called()
            live = json.loads(lambda_handler({"path":"/api/dashboard","httpMethod":"GET","queryStringParameters":{"mode":"live","scenario":"normal"}})["body"])
        self.assertEqual(synthetic["source"]["provenance"], "synthetic")
        self.assertEqual(live["source"]["provenance"], "model_estimate")
        self.assertEqual(live["source"]["provider"], "Open-Meteo Forecast API")

    def test_api_live_failure_reports_explicit_fallback(self):
        failed = {"provider":"Open-Meteo Forecast API","status":"unavailable","provenance":"unavailable","observed_at":None,"retrieved_at":"2026-12-17T11:35:00+00:00","quality":["missing"],"values":{"temperature_c":None,"relative_humidity_pct":None,"wind_kmh":None},"locations":[],"provider_errors":["FLS-NI-001: URLError"]}
        with patch("app.OpenMeteoProvider") as provider_class:
            provider_class.return_value.read.return_value = failed
            result = json.loads(lambda_handler({"path":"/api/dashboard","httpMethod":"GET","queryStringParameters":{"mode":"live","scenario":"normal"}})["body"])
        source = result["source"]
        self.assertEqual(source["provenance"], "synthetic_fallback")
        self.assertEqual(source["provider"], "Deterministic demo scenario")
        self.assertEqual(source["attempted_provider"], "Open-Meteo Forecast API")
        self.assertEqual(source["provider_status"], "unavailable")
        self.assertEqual(source["fallback_source"], "Deterministic demo scenario")
        self.assertIn("provider_unavailable", source["quality"])
        self.assertIn("fallback", source["quality"])
        self.assertIsNone(source["attempted_source"]["observed_at"])
        self.assertEqual(source["values"]["temperature_c"]["value"], 27)

    def test_success_requests_coordinates_units_and_timezone(self):
        with patch("app.urlopen", side_effect=[FakeResponse(weather_payload()) for _ in ASSETS]) as mocked:
            result = OpenMeteoProvider().read(datetime(2026,12,17,12,tzinfo=timezone.utc))
        self.assertEqual(result["provenance"], "model_estimate")
        self.assertIn("not a direct sensor", result["observation_kind"])
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertEqual(len(result["locations"]), len(ASSETS))
        self.assertEqual(mocked.call_count, len(ASSETS))
        self.assertEqual(result["values"]["wind_kmh"]["unit"], "km/h")
        self.assertEqual(result["pollution"]["status"], "not_requested")

    def test_missing_values_and_bad_json_are_not_fabricated(self):
        with patch("app.urlopen", side_effect=[FakeResponse(weather_payload(temperature_2m=None,relative_humidity_2m=float("nan"),wind_speed_10m=12))] + [FakeResponse({"current": []}) for _ in ASSETS[1:]]):
            result = OpenMeteoProvider().read(datetime.now(timezone.utc))
        self.assertEqual(result["status"], "available")
        self.assertIn("partial", result["quality"])
        self.assertIsNone(result["values"]["temperature_c"])
        self.assertIsNone(result["locations"][0]["values"]["relative_humidity_pct"])

    def test_timeout_and_provider_failure_are_handled(self):
        with patch("app.urlopen", side_effect=URLError("offline")):
            result = OpenMeteoProvider().read(datetime.now(timezone.utc))
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("missing", result["quality"])
        self.assertEqual(len(result["provider_errors"]), len(ASSETS))

    def test_http_error_and_invalid_json_are_handled(self):
        malformed = FakeResponse({})
        malformed.read = lambda: b"{invalid json"
        failures = [HTTPError("https://api.open-meteo.com", 503, "busy", {}, None), malformed]
        failures += [FakeResponse({"current": {"time": "bad"}, "current_units": {}}) for _ in ASSETS[2:]]
        with patch("app.urlopen", side_effect=failures):
            result = OpenMeteoProvider().read(datetime.now(timezone.utc))
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("missing", result["quality"])
        self.assertEqual(len(result["provider_errors"]), len(ASSETS))

    def test_old_model_timestamp_is_stale(self):
        now = datetime(2026, 12, 17, 12, tzinfo=timezone.utc)
        payload = weather_payload(time="2026-12-17T06:00")
        with patch("app.urlopen", side_effect=[FakeResponse(payload) for _ in ASSETS]):
            result = OpenMeteoProvider().read(now)
        self.assertIn("stale", result["quality"])

    def test_live_failure_gets_explicit_deterministic_fallback(self):
        failing = OpenMeteoProvider(opener=lambda *a, **k: (_ for _ in ()).throw(TimeoutError()))
        first = dashboard("normal", datetime(2026,12,17,tzinfo=timezone.utc), mode="live", provider=failing)
        second = dashboard("normal", datetime(2026,12,17,tzinfo=timezone.utc), mode="live", provider=failing)
        self.assertEqual(first["source"]["provenance"], "synthetic_fallback")
        self.assertIn("fallback", first["source"]["quality"])
        self.assertEqual(first["source"]["values"], second["source"]["values"])

class RiskTests(unittest.TestCase):
    def test_boundaries(self):
        for score, category in [(0,"Low"),(24.99,"Low"),(25,"Medium"),(49.99,"Medium"),(50,"High"),(74.99,"High"),(75,"Critical"),(100,"Critical")]:
            self.assertEqual(score_risk({k:score for k in ("moisture","pollution","vulnerability","degradation","consequence")})["category"], category)
    def test_validation_and_explanations(self):
        with self.assertRaises(ValueError): score_risk({"moisture":101})
        result = score_risk(dict(moisture=50,pollution=40,vulnerability=30,degradation=20,consequence=10))
        self.assertEqual(result["score"], 36)
        self.assertEqual(result["factors"][0]["factor"], "moisture")

class DataAndApiTests(unittest.TestCase):
    def test_provenance_and_deterministic_fallback(self):
        now = datetime(2026, 12, 17, tzinfo=timezone.utc)
        one, two = dashboard("normal", now), dashboard("normal", now)
        self.assertEqual(one["source"]["provenance"], "synthetic")
        self.assertEqual(one["assets"], two["assets"])
        self.assertEqual(one["weather"]["temperature_c"]["unit"], "°C")
    def test_missing_and_stale_quality(self):
        self.assertIn("missing", dashboard("unavailable")["source"]["quality"])
        self.assertIn("stale", dashboard("elevated-risk")["source"]["quality"])
    def test_api_dashboard_and_routes(self):
        response = lambda_handler({"path":"/api/dashboard","httpMethod":"GET","queryStringParameters":{"scenario":"elevated-risk"}})
        data = json.loads(response["body"])
        self.assertEqual(response["statusCode"], 200)
        self.assertEqual(data["scenario"], "elevated-risk")
        self.assertEqual(data["assets"], data["worklist"])
        self.assertEqual(lambda_handler({"path":"/api/assets/nope","httpMethod":"GET"})["statusCode"], 404)
        self.assertEqual(lambda_handler({"path":"/api/assignments","httpMethod":"POST","body":"{}"})["statusCode"], 400)
        self.assertEqual(lambda_handler({"path":"/api/assignments","httpMethod":"POST","body":json.dumps({"asset_id":"FLS-NI-001","assignee":"Demo"})})["statusCode"], 201)

if __name__ == "__main__": unittest.main()
