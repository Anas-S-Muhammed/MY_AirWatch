import pandas as pd

def validate_air(df):
    if df.empty: return df, ["No air-quality rows received"]
    warnings=[]
    key_cols=[c for c in ["observed_at","location_id","pollutant","source","sensor_id"] if c in df.columns]
    if key_cols and df.duplicated(key_cols).any(): warnings.append("Duplicate air-quality keys detected")
    if (df["value"] < 0).any(): warnings.append("Negative pollutant values detected")
    valid = df["latitude"].between(-90,90) & df["longitude"].between(-180,180)
    if (~valid).any(): warnings.append("Invalid coordinates detected")
    return df[df["value"].ge(0) & valid].copy(), warnings

def validate_weather(df):
    if df.empty: return df, ["No weather rows received"]
    warnings=[]
    if df.duplicated(["observed_at","location_id","source"]).any(): warnings.append("Duplicate weather keys detected")
    return df.copy(), warnings
