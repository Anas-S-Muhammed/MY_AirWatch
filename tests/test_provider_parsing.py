from __future__ import annotations

import pandas as pd

from src.ingestion.open_meteo import fetch_with_snapshots as fetch_weather
from src.ingestion.open_meteo_air_quality import fetch_with_snapshots as fetch_air


def test_weather_parsing_handles_valid_and_null_optional_fields(monkeypatch):
    sample_payload = {
        "hourly": {
            "time": ["2026-10-14T00:00:00Z", "2026-10-14T01:00:00Z"],
            "temperature_2m": [28.5, None],
            "relative_humidity_2m": [80.0, 75.0],
            "precipitation": [0.0, None],
            "wind_speed_10m": [12.0, 10.0],
            "wind_direction_10m": [180.0, 190.0],
            "surface_pressure": [1012.0, 1011.0],
        }
    }

    def mock_get_json(url, params=None, headers=None, client=None, timeout=None):
        return sample_payload, 200, 0.05

    monkeypatch.setattr("src.ingestion.open_meteo.get_json", mock_get_json)

    df, health, snapshots = fetch_weather("run-test", past_days=1)
    assert not df.empty
    assert len(snapshots) > 0
    # First row has temperature 28.5, second has None
    assert df.iloc[0]["temperature_c"] == 28.5
    assert pd.isna(df.iloc[1]["temperature_c"])
    assert all(h["status"] == "ok" for _, h in health.iterrows())


def test_air_quality_parsing_handles_provider_error(monkeypatch):
    error_payload = {
        "error": True,
        "reason": "Invalid coordinate parameter",
    }

    def mock_get_json(url, params=None, headers=None, client=None, timeout=None):
        return error_payload, 200, 0.05

    monkeypatch.setattr("src.ingestion.open_meteo_air_quality.get_json", mock_get_json)

    df, health, _snapshots = fetch_air("run-test-error", days=1)
    assert df.empty
    assert not health.empty
    assert all(h["status"] == "error" for _, h in health.iterrows())
    assert any("Invalid coordinate" in str(h["error_message"]) for _, h in health.iterrows())


def test_air_quality_parsing_handles_empty_arrays(monkeypatch):
    empty_payload = {
        "hourly": {
            "time": [],
            "pm2_5": [],
            "pm10": [],
        }
    }

    def mock_get_json(url, params=None, headers=None, client=None, timeout=None):
        return empty_payload, 200, 0.05

    monkeypatch.setattr("src.ingestion.open_meteo_air_quality.get_json", mock_get_json)

    df, health, _snapshots = fetch_air("run-empty", days=1)
    assert df.empty
    assert all(h["status"] == "empty" for _, h in health.iterrows())


def test_weather_parsing_skips_malformed_timestamps(monkeypatch):
    payload = {
        "hourly": {
            "time": ["not-a-timestamp", "2026-10-14T02:00:00Z"],
            "temperature_2m": [30.0, 31.0],
            "relative_humidity_2m": [70.0, 68.0],
            "precipitation": [0.0, 0.0],
            "wind_speed_10m": [5.0, 6.0],
            "wind_direction_10m": [90.0, 95.0],
            "surface_pressure": [1010.0, 1010.0],
        }
    }

    def mock_get_json(url, params=None, headers=None, client=None, timeout=None):
        return payload, 200, 0.05

    monkeypatch.setattr("src.ingestion.open_meteo.get_json", mock_get_json)

    df, _health, _ = fetch_weather("run-malformed", past_days=1)
    # The malformed timestamp is skipped; the valid one is preserved
    assert not df.empty
    assert all(df["observed_at"].notna())
