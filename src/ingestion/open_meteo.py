from __future__ import annotations

import logging
import time
from typing import Any

import httpx
import pandas as pd

from ..settings import (
    locations,
    open_meteo_base_url,
    request_delay_seconds,
    request_timeout_seconds,
)
from .http import ProviderError, get_json, sanitize_message

log = logging.getLogger("my_airwatch.ingestion.weather")

HOURLY_FIELDS = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
    "wind_direction_10m",
    "surface_pressure",
)


def fetch_with_snapshots(
    run_id: str, past_days: int = 2, forecast_days: int = 1
) -> tuple[pd.DataFrame, pd.DataFrame, list[dict[str, Any]]]:
    rows: list[dict[str, Any]] = []
    health: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []

    url = open_meteo_base_url()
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
                "hourly": ",".join(HOURLY_FIELDS),
                "past_days": past_days,
                "forecast_days": forecast_days,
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
                    "source": "open_meteo_weather",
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

                    def safe_val(field: str, idx: int = i, h_dict: dict = hourly) -> float | None:
                        values = h_dict.get(field)
                        if not isinstance(values, list) or idx >= len(values):
                            return None
                        v = values[idx]
                        if v is None:
                            return None
                        try:
                            return float(v)
                        except (ValueError, TypeError):
                            return None

                    try:
                        obs_time = pd.to_datetime(timestamp, utc=True)
                    except (ValueError, TypeError):
                        continue
                    if obs_time > checked:
                        continue  # not yet observed: forecast, not data

                    rows.append({
                        "observed_at": obs_time,
                        "location_id": loc.id,
                        "location_name": loc.name,
                        "latitude": loc.latitude,
                        "longitude": loc.longitude,
                        "temperature_c": safe_val("temperature_2m"),
                        "humidity_pct": safe_val("relative_humidity_2m"),
                        "precipitation_mm": safe_val("precipitation"),
                        "wind_speed_kmh": safe_val("wind_speed_10m"),
                        "wind_direction_deg": safe_val("wind_direction_10m"),
                        "pressure_hpa": safe_val("surface_pressure"),
                        "source": "open_meteo",
                        "ingested_at": checked,
                        "run_id": run_id,
                    })
                    valid_records += 1

                health.append({
                    "checked_at": checked,
                    "source": "open_meteo",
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
                log.warning("Failed to fetch weather for %s: %s", loc.id, err_msg)
                health.append({
                    "checked_at": checked,
                    "source": "open_meteo",
                    "location_id": loc.id,
                    "http_status": getattr(exc, "status_code", None),
                    "request_seconds": None,
                    "records_received": 0,
                    "status": "error",
                    "error_message": err_msg,
                    "run_id": run_id,
                })

    return pd.DataFrame(rows), pd.DataFrame(health), snapshots


def fetch(run_id: str, past_days: int = 2, forecast_days: int = 1) -> tuple[pd.DataFrame, pd.DataFrame]:
    weather, health, _ = fetch_with_snapshots(run_id, past_days, forecast_days)
    return weather, health
