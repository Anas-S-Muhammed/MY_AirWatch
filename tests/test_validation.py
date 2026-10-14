import pandas as pd

from src.validation import validate_air, validate_weather


def test_negative_air_values_are_rejected():
    df = pd.DataFrame([{"observed_at":"2026-01-01T00:00:00Z","location_id":"x","latitude":1,"longitude":2,"value":-1,"pollutant":"pm25"}])
    clean, warnings = validate_air(df)
    assert clean.empty
    assert warnings


def test_weather_duplicates_are_reported():
    df = pd.DataFrame([{"observed_at":"2026-01-01T00:00:00Z","location_id":"x","source":"open_meteo"}] * 2)
    _, warnings = validate_weather(df)
    assert any("Duplicate" in x for x in warnings)


def test_air_timestamps_are_normalized_to_utc():
    df = pd.DataFrame([{"observed_at":"2026-01-01T08:00:00+08:00","location_id":"x","latitude":1,"longitude":2,"value":7,"pollutant":"pm25"}])
    clean, warnings = validate_air(df)
    assert not warnings
    assert str(clean.iloc[0]["observed_at"].tz) == "UTC"
    assert clean.iloc[0]["observed_at"].hour == 0


def test_invalid_air_timestamps_are_rejected():
    df = pd.DataFrame([{"observed_at":"not-a-time","location_id":"x","value":7,"pollutant":"pm25"}])
    clean, warnings = validate_air(df)
    assert clean.empty
    assert any("invalid timestamps" in warning for warning in warnings)


def test_weather_invalid_ranges_are_rejected():
    df = pd.DataFrame([{"observed_at":"2026-01-01T00:00:00Z","location_id":"x","source":"open_meteo","humidity_pct":140}])
    clean, warnings = validate_weather(df)
    assert clean.empty
    assert any("humidity_pct" in warning for warning in warnings)
