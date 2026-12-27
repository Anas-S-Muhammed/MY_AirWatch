from __future__ import annotations

import logging
import time
from typing import Any

import httpx
import pandas as pd

from ..settings import (
    locations,
    open_meteo_air_url,
    request_delay_seconds,
    request_timeout_seconds,
)
from .http import ProviderError, get_json, sanitize_message

log = logging.getLogger("my_airwatch.ingestion.air_quality")

FIELDS = {
    "pm2_5": "pm25",
    "pm10": "pm10",
    "nitrogen_dioxide": "no2",
    "ozone": "o3",
    "sulphur_dioxide": "so2",
    "carbon_monoxide": "co",
}


def fetch_with_snapshots(
    run_id: str, days: int = 2
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    health: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []

    url = open_meteo_air_url()
    delay = request_delay_seconds()
    timeout = request_timeout_seconds()

    with httpx.Client(timeout=httpx.Timeout(timeout), follow_redirects=False) as client:
        locs = locations()
        for idx, loc in enumerate(locs):
            if idx > 0 and delay > 0:
                time.sleep(delay)

            params = {
                "latitude": round(loc.latitude, 4),
                "longitude": round(loc.longitude, 4),
                "hourly": ",".join(FIELDS),
                "past_days": days,
                "forecast_days": 1,  # 1 = include today; future hours dropped below
                "timezone": "UTC",
            }
            checked = pd.Timestamp.now(tz="UTC")
            try:
                payload, http_status, seconds = get_json(
                    url, params=params, client=client, timeout=timeout
                )

                if not isinstance(payload, dict):
                    raise ProviderError("Payload root is not a dictionary")

                if payload.get("error"):
                    reason = payload.get("reason") or "Provider reported error"
                    raise ProviderError(f"Provider error: {reason}")

                snapshots.append({
                    "source": "open_meteo_air_quality",
                    "location_id": loc.id,
                    "requested_at": checked.isoformat(),
                    "params": params,
                    "payload": payload,
                })

                hourly = payload.get("hourly")
                if not isinstance(hourly, dict):
                    hourly = {}

                timestamps = hourly.get("time")
                if not isinstance(timestamps, list):
                    timestamps = []

                valid_records = 0
                for i, timestamp in enumerate(timestamps):
                    if not timestamp:
                        continue
                    try:
                        obs_time = pd.to_datetime(timestamp, utc=True)
                    except (ValueError, TypeError):
                        continue
                    if obs_time > checked:
                        continue  # not yet observed: forecast, not data

                    for field, pollutant in FIELDS.items():
                        values = hourly.get(field)
                        if not isinstance(values, list) or i >= len(values):
                            continue
                        value = values[i]
                        if value is None:
                            continue
                        try:
                            f_val = float(value)
                        except (ValueError, TypeError):
                            continue

                        rows.append({
                            "observed_at": obs_time,
                            "location_id": loc.id,
                            "location_name": loc.name,
                            "latitude": loc.latitude,
                            "longitude": loc.longitude,
                            "pollutant": pollutant,
                            "value": f_val,
                            "unit": "µg/m³",
                            "source": "open_meteo_air_quality",
                            "sensor_id": f"grid-{loc.id}",
                            "ingested_at": checked,
                            "run_id": run_id,
                        })
                        valid_records += 1

                health.append({
                    "checked_at": checked,
                    "source": "open_meteo_air_quality",
                    "location_id": loc.id,
                    "http_status": http_status,
                    "request_seconds": round(seconds, 3),
                    "records_received": valid_records,
                    "status": "ok" if valid_records > 0 else "empty",
                    "error_message": None,
                    "run_id": run_id,
                })

            except Exception as exc:  # noqa: BLE001
                err_msg = sanitize_message(str(exc))
                log.warning("Failed to fetch air quality for %s: %s", loc.id, err_msg)
                health.append({
                    "checked_at": checked,
                    "source": "open_meteo_air_quality",
                    "location_id": loc.id,
                    "http_status": getattr(exc, "status_code", None),
                    "request_seconds": None,
                    "records_received": 0,
                    "status": "error",
                    "error_message": err_msg,
                    "run_id": run_id,
                })

    return pd.DataFrame(rows), pd.DataFrame(health), snapshots


def fetch(run_id: str, days: int = 2) -> tuple[pd.DataFrame, pd.DataFrame]:
    air, health, _ = fetch_with_snapshots(run_id, days)
    return air, health
