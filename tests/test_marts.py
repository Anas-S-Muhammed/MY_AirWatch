import pandas as pd

from src.marts import detect_episodes, severity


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
    assert episodes[0]["duration_hours"] == 3
    assert episodes[0]["peak_pm25"] == 42.0
    assert episodes[0]["is_active"] is False


def test_episode_stops_across_large_observation_gap():
    times = [pd.Timestamp("2026-01-01T00:00:00Z"), pd.Timestamp("2026-01-01T01:00:00Z"), pd.Timestamp("2026-01-01T05:00:00Z"), pd.Timestamp("2026-01-01T06:00:00Z")]
    frame = pd.DataFrame({"observed_at": times, "location_id": "kl", "pm25": [40.0, 42.0, 40.0, 45.0]})
    assert detect_episodes(frame) == []
