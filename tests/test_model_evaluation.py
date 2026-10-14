import pandas as pd

from src.models.train_pm25 import evaluate_frame


def test_model_reports_insufficient_history_without_inventing_metrics():
    report = evaluate_frame(pd.DataFrame())
    assert report["model_status"] == "insufficient_history"
    assert report["accuracy"] is None
    assert report["f1"] is None


def test_model_evaluates_next_day_with_date_ordered_holdout():
    days = pd.date_range("2025-01-01", periods=80, freq="D")
    values = [40.0 if index % 2 == 0 else 10.0 for index in range(len(days))]
    frame = pd.DataFrame({
        "day": days,
        "location_id": "kl",
        "pm25_mean": values,
        "pm25_max": values,
        "pm10_mean": [value * 2 for value in values],
        "precipitation_mm": [0.0] * len(days),
        "coverage_pct": [100.0] * len(days),
    })
    report = evaluate_frame(frame)
    assert report["model_status"] == "evaluated"
    assert report["target"] == "next_day_unhealthy_pm25"
    assert report["evaluation"] == "time-ordered next-day holdout"
    assert report["training_rows"] > report["evaluation_rows"]
    assert 0 <= report["accuracy"] <= 1
