import os

import pandas as pd

from ..settings import locations
from .http import get_json

AIR_URL = os.getenv("OPEN_METEO_AIR_URL", "https://air-quality-api.open-meteo.com/v1/air-quality")
FIELDS = {"pm2_5": "pm25", "pm10": "pm10", "nitrogen_dioxide": "no2", "ozone": "o3", "sulphur_dioxide": "so2", "carbon_monoxide": "co"}


def fetch_with_snapshots(run_id, days=2):
    rows, health, snapshots = [], [], []
    for loc in locations():
        params = {"latitude": loc.latitude, "longitude": loc.longitude, "hourly": ",".join(FIELDS), "past_days": days, "forecast_days": 0, "timezone": "UTC"}
        checked = pd.Timestamp.now(tz="UTC")
        try:
            payload, http_status, seconds = get_json(AIR_URL, params=params)
            snapshots.append({"source": "open_meteo_air_quality", "location_id": loc.id, "requested_at": checked.isoformat(), "params": params, "payload": payload})
            hourly = payload.get("hourly") or {}
            timestamps = hourly.get("time") or []
            for i, timestamp in enumerate(timestamps):
                for field, pollutant in FIELDS.items():
                    values = hourly.get(field) or []
                    value = values[i] if i < len(values) else None
                    if value is None:
                        continue
                    rows.append({"observed_at": pd.to_datetime(timestamp, utc=True), "location_id": loc.id, "location_name": loc.name, "latitude": loc.latitude, "longitude": loc.longitude, "pollutant": pollutant, "value": float(value), "unit": "µg/m³", "source": "open_meteo_air_quality", "sensor_id": f"grid-{loc.id}", "ingested_at": checked, "run_id": run_id})
            health.append({"checked_at": checked, "source": "open_meteo_air_quality", "location_id": loc.id, "http_status": http_status, "request_seconds": seconds, "records_received": len(timestamps), "status": "ok" if timestamps else "empty", "error_message": None, "run_id": run_id})
        except Exception as exc:
            health.append({"checked_at": checked, "source": "open_meteo_air_quality", "location_id": loc.id, "http_status": None, "request_seconds": None, "records_received": 0, "status": "error", "error_message": str(exc)[:500], "run_id": run_id})
    return pd.DataFrame(rows), pd.DataFrame(health), snapshots


def fetch(run_id, days=2):
    air, health, _ = fetch_with_snapshots(run_id, days)
    return air, health
