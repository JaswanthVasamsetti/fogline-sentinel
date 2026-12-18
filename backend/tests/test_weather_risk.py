import io
import json
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ASSETS, OpenMeteoProvider, dashboard, score_risk

NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


def model_source(humidities=None, timestamp=None):
    humidities = humidities if humidities is not None else [50] * len(ASSETS)
    return {
        "provider": "Open-Meteo Forecast API", "status": "available",
        "provenance": "model_estimate", "quality": [],
        "retrieved_at": NOW.isoformat(), "values": {},
        "locations": [
            {"asset_id": asset["id"], "observed_at": timestamp or NOW.isoformat(),
             "values": {"relative_humidity_pct": {"value": humidity, "unit": "%"} if humidity is not None else None}}
            for asset, humidity in zip(ASSETS, humidities)
        ],
    }


def live_dashboard(source, scenario="normal"):
    provider = Mock()
    provider.read.return_value = source
    return dashboard(scenario, NOW, mode="live", provider=provider)


def risk_for(data, asset_id=ASSETS[0]["id"]):
    return next(a["risk"] for a in data["assets"] if a["id"] == asset_id)


class WeatherRiskTests(unittest.TestCase):
    def test_valid_humidity_and_provenance(self):
        risk = risk_for(live_dashboard(model_source([0, 100, 60, 70])))
        self.assertEqual(risk["components"]["moisture"], 0)
        self.assertEqual(risk["component_metadata"]["moisture"]["provenance"], "model_estimate")
        self.assertEqual(risk["component_metadata"]["moisture"]["quality"], ["fresh"])
        self.assertEqual(risk["component_metadata"]["pollution"]["provenance"], "synthetic")
        self.assertEqual(risk["components"]["pollution"], 34)

    def test_changing_humidity_scores_and_ranking(self):
        low = live_dashboard(model_source([10, 50, 60, 70]))
        high = live_dashboard(model_source([100, 50, 60, 70]))
        self.assertAlmostEqual(risk_for(high)["score"] - risk_for(low)["score"], 31.5)
        self.assertNotEqual(low["worklist"][0]["id"], high["worklist"][0]["id"])
        for data in (low, high):
            scores = [a["risk"]["score"] for a in data["worklist"]]
            self.assertEqual(scores, sorted(scores, reverse=True))
            self.assertEqual(data["assets"], data["worklist"])
            for asset in data["assets"]:
                risk = asset["risk"]
                expected = score_risk(risk["components"])
                for key in ("score", "category", "factors"):
                    self.assertEqual(risk[key], expected[key])

    def test_missing_and_invalid_humidity(self):
        for value in (None, -1, 101, float("nan"), float("inf"), True, "50"):
            with self.subTest(value=value):
                risk = risk_for(live_dashboard(model_source([value])))
                self.assertEqual(risk["components"]["moisture"], 38)
                meta = risk["component_metadata"]["moisture"]
                self.assertEqual(meta["provenance"], "synthetic")
                self.assertEqual(meta["fallback_reason"], "missing_humidity" if value is None else "invalid_humidity")
        source = model_source()
        source["locations"][0]["values"]["relative_humidity_pct"]["unit"] = "fraction"
        self.assertEqual(risk_for(live_dashboard(source))["component_metadata"]["moisture"]["fallback_reason"], "invalid_humidity")

    def test_timestamp_rules(self):
        for stamp, reason in (
            ((NOW - timedelta(hours=3, seconds=1)).isoformat(), "stale_timestamp"),
            ((NOW + timedelta(seconds=1)).isoformat(), "future_timestamp"),
            ("bad", "invalid_timestamp"), ("2026-12-18T12:00:00", "invalid_timestamp"),
        ):
            with self.subTest(stamp=stamp):
                meta = risk_for(live_dashboard(model_source(timestamp=stamp)))["component_metadata"]["moisture"]
                self.assertEqual(meta["fallback_reason"], reason)
        boundary = risk_for(live_dashboard(model_source(timestamp=(NOW - timedelta(hours=3)).isoformat())))
        self.assertEqual(boundary["component_metadata"]["moisture"]["provenance"], "model_estimate")

    def test_partial_locations_and_deterministic_fallback(self):
        source = model_source([75, None])
        source["quality"] = ["partial"]
        data = live_dashboard(source, "elevated-risk")
        self.assertEqual(risk_for(data)["components"]["moisture"], 75)
        missing = risk_for(data, ASSETS[1]["id"])
        self.assertEqual(missing["components"]["moisture"], 55)
        self.assertEqual(missing["component_metadata"]["moisture"]["fallback_reason"], "missing_humidity")
        absent = risk_for(data, ASSETS[2]["id"])
        self.assertEqual(absent["component_metadata"]["moisture"]["fallback_reason"], "missing_location")
        provider = Mock()
        provider.read.return_value = {"status": "unavailable", "provenance": "unavailable", "provider": "Open-Meteo Forecast API", "retrieved_at": NOW.isoformat()}
        one = dashboard("elevated-risk", NOW, mode="live", provider=provider)
        two = dashboard("elevated-risk", NOW, mode="live", provider=provider)
        self.assertEqual(one["assets"], two["assets"])
        self.assertEqual(risk_for(one)["components"]["moisture"], 55)
        self.assertEqual(risk_for(one)["component_metadata"]["moisture"]["fallback_reason"], "provider_unavailable")

    def test_synthetic_and_pollution_remain_synthetic(self):
        for scenario, moisture, pollution in (("normal", 38, 34), ("elevated-risk", 55, 72), ("unavailable", 38, 34)):
            risk = risk_for(dashboard(scenario, NOW))
            self.assertEqual(risk["components"]["moisture"], moisture)
            self.assertEqual(risk["components"]["pollution"], pollution)
            self.assertEqual(risk["component_metadata"]["pollution"]["provenance"], "synthetic")
            self.assertEqual(risk["component_metadata"]["moisture"]["provenance"], "synthetic")

    def test_provider_invalid_timestamp_and_units_reach_fallback(self):
        def response(time, unit):
            return io.BytesIO(json.dumps({
                "current": {"time": time, "temperature_2m": 20, "relative_humidity_2m": 60},
                "current_units": {"temperature_2m": "°C", "relative_humidity_2m": unit},
            }).encode())

        opener = Mock(side_effect=[
            response("invalid", "%"), response(NOW.isoformat(), "fraction"),
            response(NOW.isoformat(), "%"), response(NOW.isoformat(), "%"),
        ])
        source = OpenMeteoProvider(opener=opener).read(NOW)
        self.assertIn("invalid_relative_humidity_pct", source["quality"])
        data = live_dashboard(source)
        self.assertEqual(risk_for(data)["component_metadata"]["moisture"]["fallback_reason"], "invalid_timestamp")
        self.assertEqual(risk_for(data, ASSETS[1]["id"])["component_metadata"]["moisture"]["fallback_reason"], "invalid_humidity")
        self.assertEqual(risk_for(data, ASSETS[2]["id"])["components"]["moisture"], 60)


if __name__ == "__main__":
    unittest.main()
