from pathlib import Path
import pandas as pd
from .settings import ROOT, thresholds

def build(con, run_id):
    out = ROOT / "data/gold"; out.mkdir(parents=True, exist_ok=True)
    air = con.execute("SELECT * FROM air_quality_measurements").df()
    weather = con.execute("SELECT * FROM weather_measurements").df()
    if air.empty:
        return {"gold_rows":0}
    air["observed_at"] = pd.to_datetime(air["observed_at"], utc=True)
    wide = air.pivot_table(index=["observed_at","location_id","location_name"], columns="pollutant", values="value", aggfunc="mean").reset_index()
    wide.columns = [str(c) for c in wide.columns]
    if not weather.empty:
        weather["observed_at"] = pd.to_datetime(weather["observed_at"], utc=True)
        wide = pd.merge_asof(wide.sort_values("observed_at"), weather.sort_values("observed_at"), on="observed_at", by="location_id", direction="nearest", tolerance=pd.Timedelta("90min"), suffixes=("", "_weather"))
    daily = wide.assign(day=wide["observed_at"].dt.date).groupby(["day","location_id","location_name"], as_index=False).agg(pm25_mean=("pm25","mean"), pm25_max=("pm25","max"), pm10_mean=("pm10","mean"), precipitation_mm=("precipitation_mm","sum"), received_readings=("observed_at","count"))
    daily["expected_readings"] = 24
    daily["coverage_pct"] = (daily["received_readings"] / daily["expected_readings"] * 100).clip(upper=100)
    daily.to_csv(out / "daily_location_summary.csv", index=False)
    latest = wide.sort_values("observed_at").groupby("location_id", as_index=False).tail(1)
    latest["coverage_pct"] = latest["location_id"].map(daily.groupby("location_id")["coverage_pct"].mean())
    latest["status"] = latest["pm25"].apply(lambda x: "unknown" if pd.isna(x) else ("severe" if x >= thresholds()["pollutants"]["pm25"]["severe"] else "unhealthy" if x >= thresholds()["pollutants"]["pm25"]["unhealthy"] else "advisory" if x >= thresholds()["pollutants"]["pm25"]["advisory"] else "good"))
    latest.to_csv(out / "latest_location_status.csv", index=False)
    # Basic episode detection on PM2.5; only sustained runs qualify.
    episodes=[]
    if "pm25" in wide:
        for lid, group in wide.dropna(subset=["pm25"]).sort_values("observed_at").groupby("location_id"):
            g=group.copy(); g["bad"] = g["pm25"] >= thresholds()["pollutants"]["pm25"]["unhealthy"]
            start=None; values=[]
            for _, row in g.iterrows():
                if row["bad"] and start is None: start=row["observed_at"]; values=[]
                if row["bad"]: values.append(row["pm25"])
                if (not row["bad"] or row is g.iloc[-1]) and start is not None:
                    end=row["observed_at"]; duration=max(1, int((end-start).total_seconds()/3600))
                    if duration >= thresholds()["episodes"]["minimum_hours"]: episodes.append({"episode_id":f"{lid}-{start.isoformat()}","location_id":lid,"started_at":start,"ended_at":end,"duration_hours":duration,"peak_pm25":max(values or [None]),"severity":"unhealthy"})
                    start=None
    ep=pd.DataFrame(episodes, columns=["episode_id","location_id","started_at","ended_at","duration_hours","peak_pm25","severity"]); ep.to_csv(out / "pollution_episodes.csv", index=False)
    # Keep DuckDB Gold tables and exported CSVs aligned for the same build.
    for name, frame in [("daily_location_summary", daily), ("latest_location_status", latest), ("pollution_episodes", ep)]:
        con.register("gold_frame", frame)
        con.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM gold_frame")
        con.unregister("gold_frame")
    return {"gold_rows":len(daily), "episode_count":len(ep)}
