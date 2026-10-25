from __future__ import annotations

import pandas as pd

from src import storage
from src.pipeline import run_all


def test_pipeline_idempotency(tmp_path, monkeypatch):
    db_path = tmp_path / "idempotent.duckdb"
    monkeypatch.setattr(storage, "database_path", lambda: db_path)
    monkeypatch.setattr(run_all, "ROOT", tmp_path)

    fake_air_row = {
        "observed_at": pd.Timestamp("2026-10-14T00:00:00Z"),
        "location_id": "kl",
        "location_name": "Kuala Lumpur",
        "latitude": 3.14,
        "longitude": 101.68,
        "pollutant": "pm25",
        "value": 15.0,
        "unit": "µg/m³",
        "source": "open_meteo_air_quality",
        "sensor_id": "grid-kl",
        "ingested_at": pd.Timestamp.now(tz="UTC"),
        "run_id": "run-1",
    }
    air_df = pd.DataFrame([fake_air_row])
    air_health = pd.DataFrame([{
        "checked_at": pd.Timestamp.now(tz="UTC"),
        "source": "open_meteo_air_quality",
        "location_id": "kl",
        "http_status": 200,
        "request_seconds": 0.1,
        "records_received": 1,
        "status": "ok",
        "error_message": None,
        "run_id": "run-1",
    }])

    monkeypatch.setattr(run_all, "fetch_air", lambda run_id, days: (air_df, air_health, []))
    monkeypatch.setattr(run_all, "fetch_weather", lambda run_id, days, fc: (pd.DataFrame(), pd.DataFrame(), []))

    # Run 1
    code1 = run_all.main(["--days", "1"])
    assert code1 == 0

    con = storage.connect(read_only=True)
    count1 = con.execute("SELECT COUNT(*) FROM air_quality_measurements").fetchone()[0]
    con.close()
    assert count1 == 1

    # Run 2 with identical natural key
    code2 = run_all.main(["--days", "1"])
    assert code2 == 0

    con = storage.connect(read_only=True)
    count2 = con.execute("SELECT COUNT(*) FROM air_quality_measurements").fetchone()[0]
    con.close()
    # Row count must remain 1 (idempotent upsert)
    assert count2 == 1


def test_pipeline_reports_failure_when_all_sources_fail(tmp_path, monkeypatch):
    db_path = tmp_path / "fail.duckdb"
    monkeypatch.setattr(storage, "database_path", lambda: db_path)
    monkeypatch.setattr(run_all, "ROOT", tmp_path)

    err_health = pd.DataFrame([{
        "checked_at": pd.Timestamp.now(tz="UTC"),
        "source": "open_meteo",
        "location_id": "kl",
        "http_status": 500,
        "request_seconds": None,
        "records_received": 0,
        "status": "error",
        "error_message": "Provider failed",
        "run_id": "run-err",
    }])

    monkeypatch.setattr(run_all, "fetch_air", lambda run_id, days: (pd.DataFrame(), err_health, []))
    monkeypatch.setattr(run_all, "fetch_weather", lambda run_id, days, fc: (pd.DataFrame(), err_health, []))

    code = run_all.main(["--days", "1"])
    assert code == 1  # non-zero on failed status

    con = storage.connect(read_only=True)
    latest_run = con.execute("SELECT status FROM pipeline_runs ORDER BY started_at DESC LIMIT 1").fetchone()
    con.close()
    assert latest_run[0] == "failed"
