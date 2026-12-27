import duckdb
from fastapi.testclient import TestClient

from app import api


def test_weather_history_returns_rows_in_time_order(tmp_path, monkeypatch):
    path = tmp_path / "weather.duckdb"
    con = duckdb.connect(str(path))
    con.execute(
        "CREATE TABLE weather_measurements "
        "(observed_at TIMESTAMP, location_id VARCHAR, location_name VARCHAR, temperature_c DOUBLE)"
    )
    con.execute("""
        INSERT INTO weather_measurements VALUES
        (CURRENT_TIMESTAMP - INTERVAL '1 day', 'kl', 'Kuala Lumpur', 30),
        (CURRENT_TIMESTAMP - INTERVAL '2 days', 'kl', 'Kuala Lumpur', 28)
    """)
    con.close()
    monkeypatch.setattr(api, "database_path", lambda: path)

    response = TestClient(api.app).get("/api/v1/weather/history?location_id=kl&days=7")
    assert [row["temperature_c"] for row in response.json()] == [28, 30]


def test_liveness_endpoint_returns_alive():
    client = TestClient(api.app)
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_readiness_reports_not_ready_on_missing_warehouse(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "database_path", lambda: tmp_path / "missing.duckdb")
    client = TestClient(api.app)
    response = client.get("/health/ready")
    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert "Warehouse database is not initialized" in payload["detail"]
    # Path must not be disclosed
    assert str(tmp_path) not in response.text


def test_readiness_reports_ready_on_initialized_warehouse(tmp_path, monkeypatch):
    db_path = tmp_path / "ready.duckdb"
    con = duckdb.connect(str(db_path))
    con.execute("CREATE TABLE pipeline_runs (run_id VARCHAR PRIMARY KEY, started_at TIMESTAMPTZ)")
    con.close()

    monkeypatch.setattr(api, "database_path", lambda: db_path)
    client = TestClient(api.app)
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_health_empty_warehouse_is_unknown_without_path_disclosure(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "database_path", lambda: tmp_path / "missing.duckdb")
    response = TestClient(api.app).get("/api/v1/health")
    assert response.status_code == 503
    assert response.json()["status"] == "unknown"
    assert "database" not in response.json()
    assert str(tmp_path) not in response.text


def test_overview_serializes_configured_locations_without_fake_readings(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "database_path", lambda: tmp_path / "missing.duckdb")
    response = TestClient(api.app).get("/api/v1/overview")
    assert response.status_code == 200
    payload = response.json()
    assert payload["locations_monitored"] > 0
    assert payload["locations_reporting"] == 0
    assert payload["highest_pm25"] is None
    assert all(location["pm25"] is None for location in payload["locations"])


def test_air_history_limit_keeps_newest_rows_in_chronological_order(tmp_path, monkeypatch):
    path = tmp_path / "history.duckdb"
    con = duckdb.connect(str(path))
    con.execute("""
        CREATE TABLE air_quality_measurements (
            observed_at TIMESTAMP, location_id VARCHAR, location_name VARCHAR,
            pollutant VARCHAR, value DOUBLE, unit VARCHAR, source VARCHAR
        )
    """)
    con.execute("""
        INSERT INTO air_quality_measurements VALUES
        (CURRENT_TIMESTAMP - INTERVAL '3 days', 'kl', 'Kuala Lumpur', 'pm25', 10, 'ug/m3', 'test'),
        (CURRENT_TIMESTAMP - INTERVAL '2 days', 'kl', 'Kuala Lumpur', 'pm25', 20, 'ug/m3', 'test'),
        (CURRENT_TIMESTAMP - INTERVAL '1 day', 'kl', 'Kuala Lumpur', 'pm25', 30, 'ug/m3', 'test')
    """)
    con.close()
    monkeypatch.setattr(api, "database_path", lambda: path)

    response = TestClient(api.app).get(
        "/api/v1/air-quality/history?location_id=kl&days=7&limit=2"
    )

    assert response.status_code == 200
    assert [row["value"] for row in response.json()] == [20, 30]


def test_sql_injection_attempts_in_location_id_are_rejected():
    client = TestClient(api.app)
    # Attempt SQL injection strings
    bad_inputs = [
        "' OR '1'='1",
        "kl; DROP TABLE air_quality_measurements;--",
        "kl UNION SELECT * FROM secrets--",
        "../traversal",
        "<script>alert(1)</script>",
    ]
    for bad in bad_inputs:
        response = client.get(f"/api/v1/air-quality/history?location_id={bad}")
        assert response.status_code == 400
        assert "Invalid location_id format" in response.text


def test_error_payload_does_not_reveal_injected_secrets_or_paths(tmp_path, monkeypatch):
    db_path = tmp_path / "corrupt.duckdb"
    db_path.write_text("corrupted content not duckdb database")
    monkeypatch.setattr(api, "database_path", lambda: db_path)

    secret = "SUPER_SECRET_TOKEN_XYZ_12345"
    client = TestClient(api.app)
    response = client.get("/api/v1/data-health")
    # Response must be 500 without leaking file path or any internal trace
    assert response.status_code == 500
    assert secret not in response.text
    assert str(tmp_path) not in response.text


def test_health_failed_on_corrupt_warehouse_returns_503(tmp_path, monkeypatch):
    db_path = tmp_path / "corrupt.duckdb"
    db_path.write_text("not a duckdb database")
    monkeypatch.setattr(api, "database_path", lambda: db_path)
    response = TestClient(api.app).get("/health")
    assert response.status_code == 503
    assert response.json()["status"] == "failed"


def test_security_headers_present_on_api_responses(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "database_path", lambda: tmp_path / "missing.duckdb")
    response = TestClient(api.app).get("/health/live")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Request-ID"]


def test_docs_disabled_in_production(monkeypatch):
    import importlib

    monkeypatch.setenv("APP_ENV", "production")
    try:
        importlib.reload(api)
        assert api.app.docs_url is None
        assert api.app.openapi_url is None
    finally:
        monkeypatch.undo()
        importlib.reload(api)


def _seeded_warehouse(tmp_path):
    from pathlib import Path

    schema_sql = (Path(__file__).resolve().parents[1] / "db" / "schema.sql").read_text(
        encoding="utf-8"
    )
    db_path = tmp_path / "seeded.duckdb"
    con = duckdb.connect(str(db_path))
    con.execute(schema_sql)
    con.execute(
        "INSERT INTO pipeline_runs (run_id, started_at, finished_at, status, mode, "
        "records_fetched, records_rejected, warning_count, duration_seconds) VALUES "
        "('run-1', CURRENT_TIMESTAMP - INTERVAL '1 hour', CURRENT_TIMESTAMP - INTERVAL '59 minutes', "
        "'success', 'incremental', 100, 0, 0, 60.0)"
    )
    con.execute(
        "INSERT INTO latest_location_status "
        "(location_id, location_name, latest_observed_at, pm25, pm10, latitude, longitude, "
        "temperature_c, precipitation_mm, coverage_pct, status) VALUES "
        "('kuala_lumpur', 'Kuala Lumpur', CURRENT_TIMESTAMP - INTERVAL '1 hour', 18.4, 30.0, "
        "3.139, 101.687, 30.0, 0.0, 83.0, 'advisory')"
    )
    con.execute(
        "INSERT INTO air_quality_measurements "
        "(observed_at, location_id, location_name, pollutant, value, unit, source, sensor_id) VALUES "
        "(CURRENT_TIMESTAMP - INTERVAL '2 hours', 'kuala_lumpur', 'Kuala Lumpur', 'pm25', 18.4, 'ug/m3', 'open_meteo_air_quality', 'grid-kuala_lumpur'), "
        "(CURRENT_TIMESTAMP - INTERVAL '1 hour', 'kuala_lumpur', 'Kuala Lumpur', 'pm25', 20.0, 'ug/m3', 'open_meteo_air_quality', 'grid-kuala_lumpur')"
    )
    con.execute(
        "INSERT INTO weather_measurements "
        "(observed_at, location_id, location_name, temperature_c, humidity_pct, precipitation_mm, "
        "wind_speed_kmh, wind_direction_deg, pressure_hpa, source) VALUES "
        "(CURRENT_TIMESTAMP - INTERVAL '1 hour', 'kuala_lumpur', 'Kuala Lumpur', 30.0, 70.0, 0.0, "
        "10.0, 180.0, 1008.0, 'open_meteo')"
    )
    con.execute(
        "INSERT INTO pollution_episodes "
        "(episode_id, location_id, location_name, started_at, ended_at, duration_hours, "
        "observation_count, elapsed_hours, peak_pm25, severity, is_active, run_id) VALUES "
        "('kuala_lumpur-ep', 'kuala_lumpur', 'Kuala Lumpur', CURRENT_TIMESTAMP - INTERVAL '3 hours', "
        "CURRENT_TIMESTAMP - INTERVAL '1 hour', 3, 3, 2, 42.0, 'unhealthy', TRUE, 'run-1')"
    )
    con.execute(
        "INSERT INTO alerts (alert_id, alert_type, location_id, severity, triggered_at, "
        "metric_value, threshold_value, message, run_id) VALUES "
        "('kuala_lumpur-alert', 'threshold_exceedance', 'kuala_lumpur', 'unhealthy', "
        "CURRENT_TIMESTAMP - INTERVAL '1 hour', 40.0, 35.0, 'test alert', 'run-1')"
    )
    con.execute(
        "INSERT INTO model_evaluation (model_status, rows, training_rows, evaluation_rows, "
        "features, target, evaluation, run_id) VALUES "
        "('insufficient_history', 0, 0, 0, 'pm25_mean', 'next_day_unhealthy_pm25', 'holdout', 'run-1')"
    )
    con.execute(
        "INSERT INTO source_health (checked_at, source, location_id, http_status, "
        "records_received, request_seconds, status, run_id) VALUES "
        "(CURRENT_TIMESTAMP - INTERVAL '1 hour', 'open_meteo_air_quality', 'kuala_lumpur', "
        "200, 24, 0.5, 'ok', 'run-1')"
    )
    con.close()
    return db_path


def test_seeded_warehouse_endpoint_contracts(tmp_path, monkeypatch):
    db_path = _seeded_warehouse(tmp_path)
    monkeypatch.setattr(api, "database_path", lambda: db_path)
    client = TestClient(api.app)

    locations = client.get("/api/v1/locations")
    assert locations.status_code == 200
    kl = next(r for r in locations.json() if r["location_id"] == "kuala_lumpur")
    assert kl["pm25"] == 18.4 and kl["status"] == "advisory"

    overview = client.get("/api/v1/overview")
    assert overview.status_code == 200
    assert overview.json()["thresholds"]["pollutants"]["pm25"]["advisory"] == 15
    assert overview.json()["highest_pm25"] == 18.4

    assert client.get("/api/v1/air-quality/latest").status_code == 200

    history = client.get("/api/v1/air-quality/history?location_id=kuala_lumpur&days=7")
    assert history.status_code == 200
    assert [r["value"] for r in history.json()] == [18.4, 20.0]

    weather = client.get("/api/v1/weather/latest?location_id=kuala_lumpur")
    assert weather.status_code == 200
    assert len(weather.json()) == 1
    assert weather.json()[0]["temperature_c"] == 30.0

    episodes = client.get("/api/v1/episodes")
    assert episodes.status_code == 200
    assert episodes.json()[0]["observation_count"] == 3
    assert episodes.json()[0]["elapsed_hours"] == 2

    alerts = client.get("/api/v1/alerts")
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1

    model = client.get("/api/v1/model-evaluation")
    assert model.status_code == 200
    assert model.json()[0]["model_status"] == "insufficient_history"

    runs = client.get("/api/v1/pipeline/runs")
    assert runs.status_code == 200
    assert runs.json()[0]["run_id"] == "run-1"
    assert runs.json()[0]["duration_seconds"] == 60.0

    health = client.get("/api/v1/data-health")
    assert health.status_code == 200
    assert health.json()["state"] in ("healthy", "degraded", "stale")
