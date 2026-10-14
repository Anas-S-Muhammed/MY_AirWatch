import os
import pandas as pd
from .http import get_json
from ..settings import locations

# Kept in this module so the project can later swap in OpenAQ without changing
# the pipeline contract. The default endpoint is public and keyless.
AIR_URL = os.getenv("OPEN_METEO_AIR_URL", "https://air-quality-api.open-meteo.com/v1/air-quality")

def fetch(run_id, days=2):
    rows, health = [], []
    for loc in locations():
        params = {"latitude": loc.latitude, "longitude": loc.longitude, "hourly": "pm2_5,pm10,nitrogen_dioxide,ozone,sulphur_dioxide,carbon_monoxide", "past_days": days, "forecast_days": 0, "timezone": "UTC"}
        try:
            payload, status, seconds = get_json(AIR_URL, params=params)
            hourly = payload.get("hourly", {})
            timestamps = hourly.get("time", [])
            field_map = {"pm2_5":"pm25", "pm10":"pm10", "nitrogen_dioxide":"no2", "ozone":"o3", "sulphur_dioxide":"so2", "carbon_monoxide":"co"}
            for i, timestamp in enumerate(timestamps):
                for source_field, pollutant in field_map.items():
                    values = hourly.get(source_field, [])
                    value = values[i] if i < len(values) else None
                    if value is None: continue
                    rows.append({"observed_at": pd.to_datetime(timestamp, utc=True), "location_id": loc.id, "location_name": loc.name, "latitude": loc.latitude, "longitude": loc.longitude, "pollutant": pollutant, "value": float(value), "unit": "µg/m³", "source": "open_meteo_air_quality", "sensor_id": f"grid-{loc.id}", "ingested_at": pd.Timestamp.now(tz="UTC"), "run_id": run_id})
            health.append({"checked_at":pd.Timestamp.now(tz="UTC"), "source":"open_meteo_air_quality", "location_id":loc.id, "http_status":status, "request_seconds":seconds, "records_received":len(timestamps), "status":"ok", "error_message":None, "run_id":run_id})
        except Exception as exc:
            health.append({"checked_at":pd.Timestamp.now(tz="UTC"), "source":"open_meteo_air_quality", "location_id":loc.id, "http_status":None, "request_seconds":None, "records_received":0, "status":"error", "error_message":str(exc)[:500], "run_id":run_id})
    return pd.DataFrame(rows), pd.DataFrame(health)
