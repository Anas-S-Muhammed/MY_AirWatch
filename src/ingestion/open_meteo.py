import os
import pandas as pd
from .http import get_json
from ..settings import locations

URL = os.getenv("OPEN_METEO_BASE_URL", "https://api.open-meteo.com/v1/forecast")

def fetch(run_id, past_days=2, forecast_days=1):
    rows, health = [], []
    for loc in locations():
        params = {"latitude":loc.latitude,"longitude":loc.longitude,"hourly":"temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_direction_10m,surface_pressure","past_days":past_days,"forecast_days":forecast_days,"timezone":"UTC"}
        try:
            payload, status, seconds = get_json(URL, params=params)
            h = payload.get("hourly", {})
            for i, timestamp in enumerate(h.get("time", [])):
                rows.append({"observed_at":pd.to_datetime(timestamp, utc=True),"location_id":loc.id,"location_name":loc.name,"latitude":loc.latitude,"longitude":loc.longitude,"temperature_c":h.get("temperature_2m", [None])[i],"humidity_pct":h.get("relative_humidity_2m", [None])[i],"precipitation_mm":h.get("precipitation", [None])[i],"wind_speed_kmh":h.get("wind_speed_10m", [None])[i],"wind_direction_deg":h.get("wind_direction_10m", [None])[i],"pressure_hpa":h.get("surface_pressure", [None])[i],"source":"open_meteo","ingested_at":pd.Timestamp.now(tz="UTC"),"run_id":run_id})
            health.append({"checked_at":pd.Timestamp.now(tz="UTC"),"source":"open_meteo","location_id":loc.id,"http_status":status,"request_seconds":seconds,"records_received":len(h.get("time", [])),"status":"ok","error_message":None,"run_id":run_id})
        except Exception as exc:
            health.append({"checked_at":pd.Timestamp.now(tz="UTC"),"source":"open_meteo","location_id":loc.id,"http_status":None,"request_seconds":None,"records_received":0,"status":"error","error_message":str(exc)[:500],"run_id":run_id})
    return pd.DataFrame(rows), pd.DataFrame(health)
