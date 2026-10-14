from __future__ import annotations

import argparse
import json
import uuid
from datetime import datetime, timezone

import pandas as pd

from ..ingestion.open_meteo import fetch_with_snapshots as fetch_weather
from ..ingestion.open_meteo_air_quality import fetch_with_snapshots as fetch_air
from ..marts import build
from ..settings import ROOT
from ..storage import connect, write_df
from ..validation import validate_air, validate_weather


def _save_bronze(snapshots, run_id, started_at):
    day = started_at.strftime("%Y-%m-%d")
    for item in snapshots:
        source = item["source"]
        folder = ROOT / "data" / "bronze" / f"source={source}" / f"ingestion_date={day}" / f"run_id={run_id}"
        folder.mkdir(parents=True, exist_ok=True)
        record = {**item, "run_id": run_id, "ingested_at": datetime.now(timezone.utc).isoformat()}
        target = folder / f"location_id={item['location_id']}.json"
        target.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ingest and model MY AirWatch observations.")
    parser.add_argument("--days", type=int, default=2, choices=range(1, 31), metavar="1..30", help="past days to request from public source APIs")
    args = parser.parse_args(argv)
    run_id = str(uuid.uuid4())
    started = pd.Timestamp.now(tz="UTC")
    warnings, records, rejected, gold = [], 0, 0, {}
    con = connect()
    status, error = "failed", None
    try:
        air, air_health, air_raw = fetch_air(run_id, args.days)
        weather, weather_health, weather_raw = fetch_weather(run_id, args.days, 0)
        _save_bronze(air_raw + weather_raw, run_id, started)
        raw_count = len(air) + len(weather)
        air, air_warnings = validate_air(air)
        weather, weather_warnings = validate_weather(weather)
        rejected = raw_count - len(air) - len(weather)
        warnings.extend(air_warnings + weather_warnings)
        health = pd.concat([air_health, weather_health], ignore_index=True)
        failures = int(health["status"].eq("error").sum()) if not health.empty else 0
        empty_sources = int(health["status"].eq("empty").sum()) if not health.empty else 0
        for frame, table in ((air, "air_quality_measurements"), (weather, "weather_measurements"), (health, "source_health")):
            if not frame.empty:
                write_df(con, table, frame, mode="append" if table == "source_health" else "upsert")
        records = len(air) + len(weather)
        gold = build(con, run_id)
        if failures and not records:
            status = "failed"
        elif failures or empty_sources or warnings or not records:
            status = "degraded"
        else:
            status = "success"
        if failures:
            warnings.append(f"{failures} source request(s) failed after bounded retries.")
        if empty_sources:
            warnings.append(f"{empty_sources} source request(s) returned no observations.")
    except Exception as exc:
        error = f"{type(exc).__name__}: {str(exc)[:400]}"
        warnings.append("Pipeline run stopped before all stages completed.")
    finished = pd.Timestamp.now(tz="UTC")
    elapsed = (finished - started).total_seconds()
    con.execute(
        "INSERT OR REPLACE INTO pipeline_runs (run_id,started_at,finished_at,status,mode,records_fetched,records_rejected,warning_count,error_message,duration_seconds) VALUES (?,?,?,?,?,?,?,?,?,?)",
        [run_id, started, finished, status, "incremental", records, rejected, len(warnings), error, elapsed],
    )
    con.close()
    report = {"run_id": run_id, "started_at": str(started), "finished_at": str(finished), "duration_seconds": round(elapsed, 3), "status": status, "records_fetched": records, "records_rejected": rejected, "warnings": warnings, "gold": gold, "error": error}
    report_dir = ROOT / "reports" / "runs"
    report_dir.mkdir(parents=True, exist_ok=True)
    (report_dir / f"{run_id}.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps(report, indent=2, default=str))
    return 0 if status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
