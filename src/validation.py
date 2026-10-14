import pandas as pd


def _normalize_times(frame, warnings):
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


def validate_air(df):
    if df.empty:
        return df, ["No air-quality rows received"]
    warnings = []
    clean = _normalize_times(df, warnings)
    if "value" not in clean:
        return clean.iloc[0:0], warnings + ["Missing required pollutant value column"]
    clean["value"] = pd.to_numeric(clean["value"], errors="coerce")
    invalid = clean["value"].isna() | clean["value"].lt(0)
    if invalid.any():
        warnings.append(f"Rejected {int(invalid.sum())} missing, invalid or negative pollutant value(s)")
        clean = clean.loc[~invalid].copy()
    if {"latitude", "longitude"}.issubset(clean.columns):
        coords = pd.to_numeric(clean["latitude"], errors="coerce").between(-90, 90) & pd.to_numeric(clean["longitude"], errors="coerce").between(-180, 180)
        if (~coords).any():
            warnings.append(f"Rejected {int((~coords).sum())} row(s) with invalid coordinates")
            clean = clean.loc[coords].copy()
    keys = [c for c in ["observed_at", "location_id", "pollutant", "source", "sensor_id"] if c in clean.columns]
    if keys and clean.duplicated(keys).any():
        warnings.append("Duplicate air-quality keys detected")
    return clean.drop_duplicates(keys, keep="last") if keys else clean, warnings


def validate_weather(df):
    if df.empty:
        return df, ["No weather rows received"]
    warnings = []
    clean = _normalize_times(df, warnings)
    if {"latitude", "longitude"}.issubset(clean.columns):
        coords = pd.to_numeric(clean["latitude"], errors="coerce").between(-90, 90) & pd.to_numeric(clean["longitude"], errors="coerce").between(-180, 180)
        if (~coords).any():
            warnings.append(f"Rejected {int((~coords).sum())} weather row(s) with invalid coordinates")
            clean = clean.loc[coords].copy()
    for column in ("humidity_pct", "precipitation_mm", "wind_speed_kmh"):
        if column not in clean:
            continue
        values = pd.to_numeric(clean[column], errors="coerce")
        invalid = values.isna() | values.lt(0) | ((column == "humidity_pct") & values.gt(100))
        if invalid.any():
            warnings.append(f"Rejected {int(invalid.sum())} weather row(s) with invalid {column}")
            clean = clean.loc[~invalid].copy()
        clean[column] = values.loc[clean.index]
    keys = [c for c in ["observed_at", "location_id", "source"] if c in clean.columns]
    if keys and clean.duplicated(keys).any():
        warnings.append("Duplicate weather keys detected")
    return clean.drop_duplicates(keys, keep="last") if keys else clean, warnings
