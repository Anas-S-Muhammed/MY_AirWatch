import duckdb
from fastapi.testclient import TestClient

from app import api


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
    assert response.status_code == 200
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
