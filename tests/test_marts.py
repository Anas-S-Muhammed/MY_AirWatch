import duckdb
import pandas as pd

from src.marts import build, detect_episodes, severity


def test_severity_uses_configured_thresholds():
    assert severity(0) == "good"
    assert severity(20) == "advisory"
    assert severity(40) == "unhealthy"
    assert severity(60) == "severe"
    assert severity(None) == "unknown"


def test_episode_requires_configured_consecutive_observations():
    times = pd.date_range("2026-01-01T00:00:00Z", periods=4, freq="h")
    frame = pd.DataFrame({"observed_at": times, "location_id": "kl", "pm25": [40.0, 42.0, 39.0, 10.0]})
    episodes = detect_episodes(frame)
    assert len(episodes) == 1
    # Check backwards-compatible duration_hours and explicit observation_count and elapsed_hours
    assert episodes[0]["duration_hours"] == 3
    assert episodes[0]["observation_count"] == 3
    assert episodes[0]["elapsed_hours"] == 2
    assert episodes[0]["peak_pm25"] == 42.0
    assert episodes[0]["is_active"] is False


def test_episode_stops_across_large_observation_gap():
    times = [
        pd.Timestamp("2026-01-01T00:00:00Z"),
        pd.Timestamp("2026-01-01T01:00:00Z"),
        pd.Timestamp("2026-01-01T05:00:00Z"),
        pd.Timestamp("2026-01-01T06:00:00Z"),
    ]
    frame = pd.DataFrame({"observed_at": times, "location_id": "kl", "pm25": [40.0, 42.0, 40.0, 45.0]})
    assert detect_episodes(frame) == []


def test_coverage_calculation_for_current_partial_day(tmp_path, monkeypatch):
    con = duckdb.connect(":memory:")
    # Create minimal silver tables
    con.execute("""
        CREATE TABLE air_quality_measurements (
            observed_at TIMESTAMPTZ, location_id VARCHAR, location_name VARCHAR,
            latitude DOUBLE, longitude DOUBLE, pollutant VARCHAR, value DOUBLE,
            unit VARCHAR, source VARCHAR, sensor_id VARCHAR, ingested_at TIMESTAMPTZ, run_id VARCHAR
        )
    """)
    con.execute("""
        CREATE TABLE weather_measurements (
            observed_at TIMESTAMPTZ, location_id VARCHAR, location_name VARCHAR,
            latitude DOUBLE, longitude DOUBLE, temperature_c DOUBLE, humidity_pct DOUBLE,
            precipitation_mm DOUBLE, wind_speed_kmh DOUBLE, wind_direction_deg DOUBLE,
            pressure_hpa DOUBLE, source VARCHAR, ingested_at TIMESTAMPTZ, run_id VARCHAR
        )
    """)

    pd.Timestamp.now(tz="UTC")
    # Insert readings for current day
    con.execute("""
        INSERT INTO air_quality_measurements VALUES
        (CURRENT_TIMESTAMP, 'kl', 'Kuala Lumpur', 3.14, 101.68, 'pm25', 12.0, 'ug/m3', 'open_meteo_air_quality', 'grid-kl', CURRENT_TIMESTAMP, 'run-test')
    """)

    res = build(con, "run-test", output_dir=tmp_path / "gold")
    assert res["gold_rows"] >= 1
    daily = con.execute("SELECT expected_readings, coverage_pct FROM daily_location_summary WHERE location_id = 'kl'").fetchone()
    # Expected readings for today is <= 24 (based on hours elapsed so far)
    assert daily[0] <= 24
    assert daily[1] > 0
    # Gold tables are governed by schema.sql columns: run_id present and
    # model metrics typed DOUBLE even when the evaluation is all-NULL.
    alert_cols = [r[1] for r in con.execute("PRAGMA table_info('alerts')").fetchall()]
    assert "run_id" in alert_cols
    assoc_cols = [r[1] for r in con.execute("PRAGMA table_info('weather_association')").fetchall()]
    assert "run_id" in assoc_cols
    model_types = {r[1]: r[2] for r in con.execute("PRAGMA table_info('model_evaluation')").fetchall()}
    assert model_types["accuracy"] == "DOUBLE"
    assert model_types["f1"] == "DOUBLE"
    con.close()
