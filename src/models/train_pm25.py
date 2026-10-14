import json

import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import accuracy_score, f1_score

from ..settings import ROOT, thresholds
from ..storage import connect

FEATURES = ["pm25_mean", "pm25_max", "pm10_mean", "precipitation_mm", "coverage_pct"]
MIN_TRAINING_ROWS = 30


def evaluate_frame(frame):
    """Evaluate a next-day PM2.5 threshold classifier with a date-ordered holdout."""
    required = {"day", "location_id", "pm25_mean", *FEATURES}
    if frame.empty or not required.issubset(frame.columns):
        return {"model_status": "insufficient_history", "rows": 0 if frame.empty else len(frame), "training_rows": 0, "evaluation_rows": 0, "accuracy": None, "f1": None, "split_day": None, "features": ",".join(FEATURES), "target": "next_day_unhealthy_pm25", "evaluation": "time-ordered next-day holdout"}
    data = frame.copy()
    data["day"] = pd.to_datetime(data["day"], errors="coerce").dt.normalize()
    data = data.dropna(subset=["day", "location_id", "pm25_mean"]).sort_values(["location_id", "day"])
    data["target_day"] = data.groupby("location_id")["day"].shift(-1)
    data["next_pm25_mean"] = data.groupby("location_id")["pm25_mean"].shift(-1)
    consecutive = (data["target_day"] - data["day"]).dt.days.eq(1)
    data = data.loc[consecutive & data["next_pm25_mean"].notna()].copy()
    limit = float(thresholds()["pollutants"]["pm25"]["unhealthy"])
    data["target"] = (data["next_pm25_mean"] >= limit).astype(int)
    base = {"rows": len(data), "training_rows": 0, "evaluation_rows": 0, "accuracy": None, "f1": None, "split_day": None, "features": ",".join(FEATURES), "target": "next_day_unhealthy_pm25", "evaluation": "time-ordered next-day holdout"}
    days = sorted(data["target_day"].dropna().unique())
    if len(data) < MIN_TRAINING_ROWS or len(days) < 5:
        return {"model_status": "insufficient_history", **base}
    split_index = max(1, min(len(days) - 1, int(len(days) * 0.8)))
    split_day = pd.Timestamp(days[split_index])
    train = data.loc[data["target_day"] < split_day]
    test = data.loc[data["target_day"] >= split_day]
    if train.empty or test.empty or train["target"].nunique() < 2 or test["target"].nunique() < 2:
        return {"model_status": "insufficient_history", **{**base, "training_rows": len(train), "evaluation_rows": len(test), "split_day": split_day.date().isoformat()}}
    x_train = train[FEATURES].apply(pd.to_numeric, errors="coerce")
    x_test = test[FEATURES].apply(pd.to_numeric, errors="coerce")
    model = HistGradientBoostingClassifier(random_state=42)
    model.fit(x_train, train["target"])
    predicted = model.predict(x_test)
    return {"model_status": "evaluated", **{**base, "training_rows": len(train), "evaluation_rows": len(test), "accuracy": float(accuracy_score(test["target"], predicted)), "f1": float(f1_score(test["target"], predicted, zero_division=0)), "split_day": split_day.date().isoformat()}}


def save_evaluation(con, report, run_id=None):
    output = ROOT / "reports" / "models"
    output.mkdir(parents=True, exist_ok=True)
    (output / "pm25_evaluation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    row = {**report, "run_id": run_id}
    con.register("model_evaluation_row", pd.DataFrame([row]))
    try:
        con.execute("CREATE OR REPLACE TABLE model_evaluation AS SELECT * FROM model_evaluation_row")
    finally:
        con.unregister("model_evaluation_row")


def main():
    con = connect()
    frame = con.execute("SELECT * FROM daily_location_summary WHERE pm25_mean IS NOT NULL ORDER BY day,location_id").df()
    report = evaluate_frame(frame)
    save_evaluation(con, report)
    con.close()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
