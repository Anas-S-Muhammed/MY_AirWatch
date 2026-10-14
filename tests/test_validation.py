import pandas as pd
from src.validation import validate_air, validate_weather

def test_negative_air_values_are_rejected():
    df=pd.DataFrame([{"observed_at":"2026-01-01T00:00:00Z","location_id":"x","latitude":1,"longitude":2,"value":-1,"pollutant":"pm25"}])
    clean,warnings=validate_air(df)
    assert clean.empty
    assert warnings

def test_weather_duplicates_are_reported():
    df=pd.DataFrame([{"observed_at":"2026-01-01T00:00:00Z","location_id":"x","source":"open_meteo"}]*2)
    _,warnings=validate_weather(df)
    assert any("Duplicate" in x for x in warnings)
