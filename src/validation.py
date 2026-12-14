from __future__ import annotations

import numpy as np
import pandas as pd


def _normalize_times(frame: pd.DataFrame, warnings: list[str]) -> pd.DataFrame:
    result = frame.copy()
    if "observed_at" not in result:
        warnings.append("Missing required observed_at timestamp column")
        return result.iloc[0:0]
    result["observed_at"] = pd.to_datetime(result["observed_at"], utc=True, errors="coerce")
    invalid = result["observed_at"].isna()
    if invalid.any():
        warnings.append(f"Rejected {int(invalid.sum())} row(s) with invalid timestamps")
        result = result.loc[~invalid].copy()
    return result


def validate_air(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if df.empty:
        return df, ["No air-quality rows received"]
    warnings: list[str] = []
    clean = _normalize_times(df, warnings)
    if "value" not in clean:
        return clean.iloc[0:0], warnings + ["Missing required pollutant value column"]

    clean["value"] = pd.to_numeric(clean["value"], errors="coerce")
    invalid = clean["value"].isna() | clean["value"].lt(0)
    if invalid.any():
        warnings.append(f"Rejected {int(invalid.sum())} missing, invalid or negative pollutant value(s)")
        clean = clean.loc[~invalid].copy()

    if {"latitude", "longitude"}.issubset(clean.columns):
        lat = pd.to_numeric(clean["latitude"], errors="coerce")
        lon = pd.to_numeric(clean["longitude"], errors="coerce")
        coords = lat.between(-90, 90) & lon.between(-180, 180)
        if (~coords).any():
            warnings.append(f"Rejected {int((~coords).sum())} row(s) with invalid coordinates")
            clean = clean.loc[coords].copy()

    keys = [c for c in ["observed_at", "location_id", "pollutant", "source", "sensor_id"] if c in clean.columns]
    clean = _reject_null_keys(clean, keys, warnings, "air-quality")
    if keys and clean.duplicated(keys).any():
        warnings.append("Duplicate air-quality keys detected")
        clean = clean.drop_duplicates(keys, keep="last")

    return clean, warnings


def validate_weather(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    if df.empty:
        return df, ["No weather rows received"]
    warnings: list[str] = []
    clean = _normalize_times(df, warnings)

    if {"latitude", "longitude"}.issubset(clean.columns):
        lat = pd.to_numeric(clean["latitude"], errors="coerce")
        lon = pd.to_numeric(clean["longitude"], errors="coerce")
        coords = lat.between(-90, 90) & lon.between(-180, 180)
        if (~coords).any():
            warnings.append(f"Rejected {int((~coords).sum())} weather row(s) with invalid coordinates")
            clean = clean.loc[coords].copy()

    # Optional metric validation:
    # Null / missing optional values MUST be preserved and not cause rejection.
    # Non-null values that are non-numeric or violate physical plausibility are rejected with warnings.
    numeric_checks = {
        "humidity_pct": lambda s: s.lt(0) | s.gt(100),
        "precipitation_mm": lambda s: s.lt(0) | s.gt(1000),
        "wind_speed_kmh": lambda s: s.lt(0) | s.gt(400),
        "wind_direction_deg": lambda s: s.lt(0) | s.gt(360),
        "pressure_hpa": lambda s: s.lt(500) | s.gt(1100),
        "temperature_c": lambda s: s.lt(-50) | s.gt(65),
    }

    for column, condition in numeric_checks.items():
        if column not in clean:
            continue
        original = clean[column]
        has_value = original.notna() & ~original.isin(["", None])
        if not has_value.any():
            clean[column] = np.nan
            continue

        coerced = pd.to_numeric(original, errors="coerce")
        # Invalid if caller provided a non-null value that cannot be coerced or violates range
        invalid_metric = has_value & (coerced.isna() | condition(coerced))
        if invalid_metric.any():
            warnings.append(f"Rejected {int(invalid_metric.sum())} weather row(s) with invalid {column}")
            clean = clean.loc[~invalid_metric].copy()
            coerced = coerced.loc[clean.index]

        clean[column] = coerced

    keys = [c for c in ["observed_at", "location_id", "source"] if c in clean.columns]
    clean = _reject_null_keys(clean, keys, warnings, "weather")
    if keys and clean.duplicated(keys).any():
        warnings.append("Duplicate weather keys detected")
        clean = clean.drop_duplicates(keys, keep="last")

    return clean, warnings


def _reject_null_keys(
    frame: pd.DataFrame, keys: list[str], warnings: list[str], label: str
) -> pd.DataFrame:
    """Reject rows whose natural-key fields (when present) are null or empty.

    Nullable UNIQUE keys silently defeat warehouse idempotency, so key
    completeness is enforced here before storage. Columns absent from the
    frame are not invented; ingestion always supplies the full key set.
    """
    if not keys or frame.empty:
        return frame
    invalid = pd.Series(False, index=frame.index)
    for column in keys:
        values = frame[column]
        invalid |= values.isna() | (values.astype(str).str.strip() == "")
    if invalid.any():
        warnings.append(f"Rejected {int(invalid.sum())} {label} row(s) with missing key fields")
        return frame.loc[~invalid].copy()
    return frame
