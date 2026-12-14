import pandas as pd

from src import storage


def test_schema_adds_duration_and_measurements_upsert(tmp_path, monkeypatch):
    path = tmp_path / "warehouse.duckdb"
    monkeypatch.setattr(storage, "database_path", lambda: path)
    con = storage.connect()
    columns = ["observed_at", "location_id", "location_name", "latitude", "longitude", "pollutant", "value", "unit", "source", "sensor_id", "ingested_at", "run_id"]
    row = ["2026-01-01T00:00:00Z", "kl", "Kuala Lumpur", 3.1, 101.7, "pm25", 12.0, "ug/m3", "open_meteo_air_quality", "grid-kl", "2026-01-01T00:01:00Z", "run-1"]
    frame = pd.DataFrame([row], columns=columns)
    storage.write_df(con, "air_quality_measurements", frame, mode="upsert")
    storage.write_df(con, "air_quality_measurements", frame.assign(value=14.0), mode="upsert")
    assert con.execute("SELECT COUNT(*) FROM air_quality_measurements").fetchone()[0] == 1
    assert con.execute("SELECT value FROM air_quality_measurements").fetchone()[0] == 14.0
    assert "duration_seconds" in [r[1] for r in con.execute("PRAGMA table_info('pipeline_runs')").fetchall()]
    con.close()


def test_upsert_dedupes_even_without_unique_constraint(tmp_path, monkeypatch):
    import duckdb

    path = tmp_path / "noconstr.duckdb"
    monkeypatch.setattr(storage, "database_path", lambda: path)
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE air_quality_measurements (
            observed_at TIMESTAMPTZ, location_id VARCHAR, location_name VARCHAR,
            latitude DOUBLE, longitude DOUBLE, pollutant VARCHAR, value DOUBLE,
            unit VARCHAR, source VARCHAR, sensor_id VARCHAR,
            ingested_at TIMESTAMPTZ, run_id VARCHAR
        )
    """)
    columns = ["observed_at", "location_id", "location_name", "latitude", "longitude", "pollutant", "value", "unit", "source", "sensor_id", "ingested_at", "run_id"]
    row = ["2026-01-01T00:00:00Z", "kl", "Kuala Lumpur", 3.1, 101.7, "pm25", 12.0, "ug/m3", "open_meteo_air_quality", "grid-kl", "2026-01-01T00:01:00Z", "run-1"]
    frame = pd.DataFrame([row], columns=columns)
    storage.write_df(con, "air_quality_measurements", frame, mode="upsert")
    storage.write_df(con, "air_quality_measurements", frame.assign(value=99.0), mode="upsert")
    assert con.execute("SELECT COUNT(*) FROM air_quality_measurements").fetchone()[0] == 1
    assert con.execute("SELECT value FROM air_quality_measurements").fetchone()[0] == 99.0
    con.close()
