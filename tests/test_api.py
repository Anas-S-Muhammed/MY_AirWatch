from fastapi.testclient import TestClient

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
