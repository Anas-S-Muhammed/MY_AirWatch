from fastapi.testclient import TestClient
import duckdb

from app import api


def test_health_empty_warehouse_is_unknown_without_path_disclosure(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "database_path", lambda: tmp_path / "missing.duckdb")
    response = TestClient(api.app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "unknown"
    assert "database" not in response.json()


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
