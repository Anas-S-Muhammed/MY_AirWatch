import os

import pandas as pd

from ..settings import locations
from .http import get_json

URL = os.getenv("OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1/forecast")
HOURLY_FIELDS = ("temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m", "wind_direction_10m", "surface_pressure")


def fetch_with_snapshots(run_id, past_days=2, forecast_days=1):
    rows, health, snapshots = [], [], []
    for loc in locations():
        params = {"latitude": loc.latitude, "longitude": loc.longitude, "hourly": ",".join(HOURLY_FIELDS), "past_days": past_days, "forecast_days": forecast_days, "timezone": "UTC"}
        checked = pd.Timestamp.now(tz="UTC")
        try:
            payload, http_status, seconds = get_json(URL, params=params)
            snapshots.append({"source": "open_meteo_weather", "location_id": loc.id, "requested_at": checked.isoformat(), "params": params, "payload": payload})
            hourly = payload.get("hourly") or {}
            timestamps = hourly.get("time") or []
            for i, timestamp in enumerate(timestamps):
                def value(field):
                    values = hourly.get(field) or []
                    return values[i] if i < len(values) else None
                rows.append({"observed_at": pd.to_datetime(timestamp, utc=True), "location_id": loc.id, "location_name": loc.name, "latitude": loc.latitude, "longitude": loc.longitude, "temperature_c": value("temperature_2m"), "humidity_pct": value("relative_humidity_2m"), "precipitation_mm": value("precipitation"), "wind_speed_kmh": value("wind_speed_10m"), "wind_direction_deg": value("wind_direction_10m"), "pressure_hpa": value("surface_pressure"), "source": "open_meteo", "ingested_at": checked, "run_id": run_id})
            health.append({"checked_at": checked, "source": "open_meteo", "location_id": loc.id, "http_status": http_status, "request_seconds": seconds, "records_received": len(timestamps), "status": "ok" if timestamps else "empty", "error_message": None, "run_id": run_id})
        except Exception as exc:
            health.append({"checked_at": checked, "source": "open_meteo", "location_id": loc.id, "http_status": None, "request_seconds": None, "records_received": 0, "status": "error", "error_message": str(exc)[:500], "run_id": run_id})
    return pd.DataFrame(rows), pd.DataFrame(health), snapshots


def fetch(run_id, past_days=2, forecast_days=1):
    weather, health, _ = fetch_with_snapshots(run_id, past_days, forecast_days)
    return weather, health
