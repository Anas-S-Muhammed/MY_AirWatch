from __future__ import annotations

import argparse
import json
import logging
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import pandas as pd

from ..ingestion.http import sanitize_message
from ..ingestion.open_meteo import fetch_with_snapshots as fetch_weather
from ..ingestion.open_meteo_air_quality import fetch_with_snapshots as fetch_air
from ..marts import build
from ..settings import (
    ROOT,
    bronze_retention_days,
    run_report_retention_days,
)
from ..storage import connect, write_df
from ..validation import validate_air, validate_weather

log = logging.getLogger("my_airwatch.pipeline")


def _sanitize_location_id(loc_id: str) -> str:
    """Validate location ID to avoid path traversal in filesystem writes."""
    if not loc_id or not re.match(r"^[a-zA-Z0-9_\-]+$", str(loc_id)):
        return "unknown_location"
    return str(loc_id)


def _save_bronze(snapshots: list[dict[str, Any]], run_id: str, started_at: datetime) -> None:
    day = started_at.strftime("%Y-%m-%d")

    for item in snapshots:
        raw_source = str(item.get("source", "unknown"))
        source = re.sub(r"[^a-zA-Z0-9_\-]", "_", raw_source)
        loc_id = _sanitize_location_id(item.get("location_id", "unknown"))

        folder = (
            ROOT / "data" / "bronze" / f"source={source}" / f"ingestion_date={day}" / f"run_id={run_id}"
        )
        folder.mkdir(parents=True, exist_ok=True)

        record = {
            **item,
            "run_id": run_id,
            "ingested_at": datetime.now(timezone.utc).isoformat(),
        }

        target = folder / f"location_id={loc_id}.json"
        tmp_target = folder / f"location_id={loc_id}.tmp"

        payload_json = json.dumps(record, ensure_ascii=False, indent=2, default=str)
        tmp_target.write_text(payload_json, encoding="utf-8")
        tmp_target.replace(target)


def _cleanup_old_artifacts() -> None:
    """Apply retention policy to Bronze snapshots and run reports."""
    now = datetime.now(timezone.utc)

    # Cleanup old bronze directories
    retention_bronze = bronze_retention_days()
    bronze_root = ROOT / "data" / "bronze"
    if bronze_root.exists():
        for source_dir in bronze_root.iterdir():
            if not source_dir.is_dir():
                continue
            for date_dir in source_dir.iterdir():
                if not date_dir.is_dir() or not date_dir.name.startswith("ingestion_date="):
                    continue
                try:
                    dir_date_str = date_dir.name.split("ingestion_date=")[-1]
                    dir_date = datetime.strptime(dir_date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    if (now - dir_date).days > retention_bronze:
                        import shutil
                        shutil.rmtree(date_dir, ignore_errors=True)
                except (ValueError, OSError):
                    pass

    # Cleanup old run reports
    retention_reports = run_report_retention_days()
    reports_dir = ROOT / "reports" / "runs"
    if reports_dir.exists():
        for report_file in reports_dir.glob("*.json"):
            try:
                mtime = datetime.fromtimestamp(report_file.stat().st_mtime, tz=timezone.utc)
                if (now - mtime).days > retention_reports:
                    report_file.unlink(missing_ok=True)
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingest and model MY AirWatch observations.")
    parser.add_argument(
        "--days",
        type=int,
        default=2,
        choices=range(1, 31),
        metavar="1..30",
        help="past days to request from public source APIs",
    )
    args = parser.parse_args(argv)
    run_id = str(uuid.uuid4())
    started = pd.Timestamp.now(tz="UTC")
    warnings: list[str] = []
    records, rejected, gold = 0, 0, {}
    records_fetched = 0
    status, error = "failed", None

    con = None
    try:
        # Fetch and validate before opening the DuckDB writer connection, so
        # the single-writer warehouse is not locked during network/provider
        # latency. The run is still recorded on failure (see except below).
        air, air_health, air_raw = fetch_air(run_id, args.days)
        weather, weather_health, weather_raw = fetch_weather(run_id, args.days, 0)

        _save_bronze(air_raw + weather_raw, run_id, started)

        raw_count = len(air) + len(weather)
        records_fetched = raw_count
        air, air_warnings = validate_air(air)
        weather, weather_warnings = validate_weather(weather)
        rejected = raw_count - len(air) - len(weather)
        warnings.extend(air_warnings + weather_warnings)

        health = pd.concat([air_health, weather_health], ignore_index=True)
        failures = int(health["status"].eq("error").sum()) if not health.empty else 0
        empty_sources = int(health["status"].eq("empty").sum()) if not health.empty else 0

        con = connect(read_only=False)
        for frame, table in (
            (air, "air_quality_measurements"),
            (weather, "weather_measurements"),
            (health, "source_health"),
        ):
            if not frame.empty:
                write_df(con, table, frame, mode="append" if table == "source_health" else "upsert")

        records = len(air) + len(weather)
        if records:
            gold = build(con, run_id, output_dir=ROOT / "data" / "gold")
        else:
            warnings.append("Gold rebuild skipped: no valid observations in this run.")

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
        error = sanitize_message(f"{type(exc).__name__}: {exc}")
        warnings.append("Pipeline run stopped before all stages completed.")
        status = "failed"
        log.exception("Pipeline failed with exception")
        if con is None:
            try:
                con = connect(read_only=False)
            except Exception:  # noqa: BLE001 - run recording is best-effort here
                con = None

    finished = pd.Timestamp.now(tz="UTC")
    elapsed = max(0.001, (finished - started).total_seconds())

    if con is not None:
        try:
            con.execute(
                "INSERT OR REPLACE INTO pipeline_runs ("
                "run_id, started_at, finished_at, status, mode, records_fetched, "
                "records_rejected, warning_count, error_message, duration_seconds"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    run_id,
                    started,
                    finished,
                    status,
                    "incremental",
                    records_fetched,
                    rejected,
                    len(warnings),
                    error,
                    elapsed,
                ],
            )
        except Exception as write_err:  # noqa: BLE001
            log.error("Failed to record pipeline run metadata: %s", write_err)
        finally:
            con.close()

    report = {
        "run_id": run_id,
        "started_at": str(started),
        "finished_at": str(finished),
        "duration_seconds": round(elapsed, 3),
        "status": status,
        "records_fetched": records_fetched,
        "records_valid": records,
        "records_rejected": rejected,
        "warnings": warnings,
        "gold": gold,
        "error": error,
    }

    report_dir = ROOT / "reports" / "runs"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_tmp = report_dir / f"{run_id}.tmp"
    report_dest = report_dir / f"{run_id}.json"
    report_tmp.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    report_tmp.replace(report_dest)

    _cleanup_old_artifacts()

    print(json.dumps(report, indent=2, default=str))
    return 0 if status != "failed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
