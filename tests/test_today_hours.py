from __future__ import annotations

import pandas as pd
import pytest

from src.ingestion import open_meteo, open_meteo_air_quality


@pytest.mark.parametrize("module", [open_meteo, open_meteo_air_quality])
def test_requests_today_and_drops_future_hours(monkeypatch, module):
    now = pd.Timestamp.now(tz="UTC").floor("h")
    past, future = now - pd.Timedelta("1h"), now + pd.Timedelta("5h")
    seen = []

    def fake_get_json(url, params=None, **_):
        seen.append(params)
        hourly = {name: [1.0, 2.0] for name in params["hourly"].split(",")}
        hourly["time"] = [past.isoformat(), future.isoformat()]
        return {"hourly": hourly}, 200, 0.01

    monkeypatch.setattr(module, "get_json", fake_get_json)
    frame, _, _ = module.fetch_with_snapshots("run", 1)

    assert all(p["forecast_days"] == 1 for p in seen)
    assert set(frame["observed_at"]) == {past}
