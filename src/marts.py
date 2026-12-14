from __future__ import annotations

from pathlib import Path

import pandas as pd

from .models.train_pm25 import evaluate_frame
from .settings import ROOT, thresholds


def severity(value: float | None, pollutant: str = "pm25") -> str:
    if value is None or pd.isna(value):
        return "unknown"
    rules = thresholds()["pollutants"][pollutant]
    if value >= rules["severe"]:
        return "severe"
    if value >= rules["unhealthy"]:
        return "unhealthy"
    if value >= rules["advisory"]:
        return "advisory"
    return "good"


def detect_episodes(wide: pd.DataFrame) -> list[dict]:
    minimum = int(thresholds()["episodes"]["minimum_hours"])
    pollutant = thresholds()["episodes"].get("pollutant", "pm25")
    limit = float(thresholds()["pollutants"][pollutant]["unhealthy"])
    episodes: list[dict] = []
    if pollutant not in wide:
        return episodes

    for location_id, group in wide.dropna(subset=[pollutant]).sort_values("observed_at").groupby("location_id"):
        points = group[["observed_at", pollutant]].sort_values("observed_at").to_dict("records")
        segment: list[dict] = []

        def close(seg: list[dict], loc_id: str, active: bool = False) -> None:
            if len(seg) >= minimum:
                start, end = seg[0]["observed_at"], seg[-1]["observed_at"]
                obs_count = len(seg)
                elapsed_hrs = max(1, round((end - start).total_seconds() / 3600))
                episodes.append({
                    "episode_id": f"{loc_id}-{start.isoformat()}",
                    "location_id": loc_id,
                    "started_at": start,
                    "ended_at": end,
                    "duration_hours": obs_count,
                    "observation_count": obs_count,
                    "elapsed_hours": elapsed_hrs,
                    "peak_pm25": max(float(p[pollutant]) for p in seg),
                    "severity": severity(max(float(p[pollutant]) for p in seg), pollutant),
                    "is_active": active,
                })

        for point in points:
            observed = point["observed_at"]
            above = float(point[pollutant]) >= limit
            if segment and (not above or (observed - segment[-1]["observed_at"]).total_seconds() > 5400):
                close(segment, location_id)
                segment = []
            if above:
                segment.append(point)

        stale_limit = float(thresholds().get("freshness", {}).get("stale_hours", 6)) * 3600
        active = bool(
            segment
            and segment[-1] == points[-1]
            and (pd.Timestamp.now(tz="UTC") - points[-1]["observed_at"]).total_seconds() <= stale_limit
        )
        close(segment, location_id, active=active)

    return episodes


def _model_frame(row: dict) -> pd.DataFrame:
    """Build the model_evaluation frame with pinned column types.

    Without explicit casts an all-NULL evaluation infers INTEGER columns for
    accuracy/f1/split_day, silently drifting from db/schema.sql.
    """
    frame = pd.DataFrame([row])
    for column in ("rows", "training_rows", "evaluation_rows"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").fillna(0).astype("int64")
    for column in ("accuracy", "f1"):
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    frame["split_day"] = frame["split_day"].astype("object")
    return frame


def build(con, run_id: str, output_dir: Path | None = None) -> dict:
    output = Path(output_dir) if output_dir is not None else ROOT / "data/gold"
    output.mkdir(parents=True, exist_ok=True)
    air = con.execute("SELECT * FROM air_quality_measurements").df()
    weather = con.execute("SELECT * FROM weather_measurements").df()

    if air.empty:
        model_row = {**evaluate_frame(pd.DataFrame()), "run_id": run_id}
        con.register("model_eval_frame", _model_frame(model_row))
        con.execute("CREATE OR REPLACE TABLE model_evaluation AS SELECT * FROM model_eval_frame")
        con.unregister("model_eval_frame")
        return {
            "gold_rows": 0,
            "episode_count": 0,
            "weather_association_status": "insufficient_history",
            "model_evaluation_status": "insufficient_history",
        }

    air["observed_at"] = pd.to_datetime(air["observed_at"], utc=True)
    air = air.drop_duplicates(
        ["observed_at", "location_id", "pollutant", "source", "sensor_id"],
        keep="last",
    )
    wide = air.pivot_table(
        index=["observed_at", "location_id", "location_name", "latitude", "longitude"],
        columns="pollutant",
        values="value",
        aggfunc="mean",
    ).reset_index()
    wide.columns = [str(column) for column in wide.columns]

    if not weather.empty:
        weather["observed_at"] = pd.to_datetime(weather["observed_at"], utc=True)
        weather = weather.drop_duplicates(["observed_at", "location_id", "source"], keep="last")
        wide = pd.merge_asof(
            wide.sort_values("observed_at"),
            weather.sort_values("observed_at"),
            on="observed_at",
            by="location_id",
            direction="nearest",
            tolerance=pd.Timedelta("90min"),
            suffixes=("", "_weather"),
        )

    wide["day"] = wide["observed_at"].dt.date
    daily = wide.groupby(["day", "location_id", "location_name"], as_index=False).agg(
        pm25_mean=("pm25", "mean") if "pm25" in wide else ("observed_at", "count"),
        pm25_max=("pm25", "max") if "pm25" in wide else ("observed_at", "count"),
        pm10_mean=("pm10", "mean") if "pm10" in wide else ("observed_at", "count"),
        precipitation_mm=("precipitation_mm", "sum") if "precipitation_mm" in wide else ("observed_at", "count"),
        received_readings=("observed_at", "nunique"),
    )

    now_utc = pd.Timestamp.now(tz="UTC")
    today_utc = now_utc.date()
    # Partial current day accounts for hours elapsed so far in UTC today
    daily["expected_readings"] = daily["day"].apply(
        lambda d: min(24, max(1, now_utc.hour + 1)) if d == today_utc else 24
    )
    daily["coverage_pct"] = (daily["received_readings"] / daily["expected_readings"] * 100).clip(upper=100)
    daily["run_id"] = run_id

    latest = wide.sort_values("observed_at").groupby("location_id", as_index=False).tail(1).copy()
    latest = latest.rename(columns={"observed_at": "latest_observed_at"})
    latest["coverage_pct"] = latest["location_id"].map(daily.groupby("location_id")["coverage_pct"].mean())
    latest["status"] = latest["pm25"].apply(severity) if "pm25" in latest else "unknown"
    latest["run_id"] = run_id

    episodes_list = detect_episodes(wide)
    episodes = pd.DataFrame(
        episodes_list,
        columns=[
            "episode_id",
            "location_id",
            "started_at",
            "ended_at",
            "duration_hours",
            "observation_count",
            "elapsed_hours",
            "peak_pm25",
            "severity",
            "is_active",
        ],
    )
    if not episodes.empty:
        episodes["location_name"] = episodes["location_id"].map(
            latest.set_index("location_id")["location_name"]
        )
        episodes["run_id"] = run_id
    else:
        episodes["location_name"] = pd.Series(dtype="object")
        episodes["run_id"] = pd.Series(dtype="object")

    coverage = daily[
        ["day", "location_id", "location_name", "expected_readings", "received_readings", "coverage_pct"]
    ].copy()
    coverage["latest_observed_at"] = coverage["location_id"].map(
        latest.set_index("location_id")["latest_observed_at"]
    )
    coverage["quality_status"] = coverage["coverage_pct"].apply(
        lambda value: "healthy" if value >= 75 else "degraded"
    )
    coverage["run_id"] = run_id

    alerts: list[dict] = []
    if "pm25" in latest:
        for row in latest.dropna(subset=["pm25"]).to_dict("records"):
            limit = float(thresholds()["pollutants"]["pm25"]["unhealthy"])
            if row["pm25"] >= limit:
                stamp = row["latest_observed_at"]
                alerts.append({
                    "alert_id": f"{row['location_id']}-{stamp.isoformat()}",
                    "alert_type": "threshold_exceedance",
                    "location_id": row["location_id"],
                    "severity": severity(row["pm25"]),
                    "triggered_at": stamp,
                    "metric_value": row["pm25"],
                    "threshold_value": limit,
                    "message": "Latest available PM2.5 observation is at or above the configured threshold.",
                    "run_id": run_id,
                })
    alerts_frame = pd.DataFrame(
        alerts,
        columns=[
            "alert_id",
            "alert_type",
            "location_id",
            "severity",
            "triggered_at",
            "metric_value",
            "threshold_value",
            "message",
            "run_id",
        ],
    )

    associations: list[dict] = []
    if "pm25" in wide:
        for field in ("temperature_c", "humidity_pct", "precipitation_mm", "wind_speed_kmh"):
            if field not in wide:
                associations.append({
                    "metric": f"pm25_vs_{field}",
                    "correlation": None,
                    "sample_size": 0,
                    "status": "unavailable",
                    "run_id": run_id,
                })
                continue
            pairs = wide[["pm25", field]].dropna()
            enough = len(pairs) >= 10 and pairs["pm25"].nunique() > 1 and pairs[field].nunique() > 1
            associations.append({
                "metric": f"pm25_vs_{field}",
                "correlation": float(pairs.corr(method="spearman").iloc[0, 1]) if enough else None,
                "sample_size": len(pairs),
                "status": "descriptive_association" if enough else "insufficient_history",
                "run_id": run_id,
            })
    association_frame = pd.DataFrame(
        associations,
        columns=["metric", "correlation", "sample_size", "status", "run_id"],
    )

    model_evaluation = _model_frame({**evaluate_frame(daily), "run_id": run_id})

    products = {
        "model_evaluation": model_evaluation,
        "daily_location_summary": daily,
        "latest_location_status": latest,
        "pollution_episodes": episodes,
        "sensor_quality_daily": coverage,
        "alerts": alerts_frame,
        "weather_association": association_frame,
    }

    for name, frame in products.items():
        con.register("gold_frame", frame)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM gold_frame")
        con.unregister("gold_frame")

        # Atomic CSV export (write temp file, then rename)
        tmp_csv = output / f"{name}.tmp"
        dest_csv = output / f"{name}.csv"
        frame.to_csv(tmp_csv, index=False)
        tmp_csv.replace(dest_csv)

    return {
        "gold_rows": len(daily),
        "episode_count": len(episodes),
        "weather_association_status": (
            "ready"
            if not association_frame.empty and association_frame["status"].eq("descriptive_association").any()
            else "insufficient_history"
        ),
        "model_evaluation_status": model_evaluation.iloc[0]["model_status"],
    }
