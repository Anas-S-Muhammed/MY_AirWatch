from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from .settings import ROOT, database_path

log = logging.getLogger("my_airwatch.storage")

CURRENT_SCHEMA_VERSION = 2

ALLOWED_TABLES = frozenset({
    "air_quality_measurements",
    "weather_measurements",
    "source_health",
    "latest_location_status",
    "daily_location_summary",
    "pollution_episodes",
    "alerts",
    "sensor_quality_daily",
    "weather_association",
    "model_evaluation",
    "pipeline_runs",
    "schema_migrations",
})

ALLOWED_MODES = frozenset({"append", "upsert", "replace"})


def _get_schema_sql() -> str:
    return (ROOT / "db/schema.sql").read_text(encoding="utf-8")


def run_migrations(con: duckdb.DuckDBPyConnection) -> None:
    """Safely apply schema migrations without destroying existing data."""
    # Ensure migration tracking table exists
    con.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TIMESTAMPTZ NOT NULL,
            description VARCHAR NOT NULL
        )
    """)

    res = con.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    current_ver = res[0] if (res and res[0] is not None) else 0

    if current_ver < 1:
        log.info("Applying schema version 1: base tables")
        con.execute(_get_schema_sql())
        con.execute(
            "INSERT OR REPLACE INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
            [1, datetime.now(timezone.utc), "Base schema initialization"],
        )
        current_ver = 1

    if current_ver < 2:
        log.info("Applying schema version 2: duration_seconds, observation_count, elapsed_hours")
        con.execute("ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS duration_seconds DOUBLE")
        con.execute("ALTER TABLE pollution_episodes ADD COLUMN IF NOT EXISTS observation_count BIGINT")
        con.execute("ALTER TABLE pollution_episodes ADD COLUMN IF NOT EXISTS elapsed_hours BIGINT")
        con.execute(
            "INSERT OR REPLACE INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
            [2, datetime.now(timezone.utc), "Added duration, observation count and elapsed hours"],
        )
        current_ver = 2


def connect(read_only: bool = False, max_retries: int = 3, retry_delay: float = 0.2) -> duckdb.DuckDBPyConnection:
    """Connect to DuckDB with directory creation, lock retry, and safe migrations."""
    path = database_path()
    if not read_only:
        path.parent.mkdir(parents=True, exist_ok=True)

    last_exc: Exception | None = None
    for attempt in range(max_retries):
        try:
            con = duckdb.connect(str(path), read_only=read_only)
            if not read_only:
                run_migrations(con)
            return con
        except duckdb.Error as exc:
            last_exc = exc
            if attempt + 1 < max_retries:
                time.sleep(retry_delay * (attempt + 1))

    raise last_exc or duckdb.Error(f"Failed to connect to DuckDB at {path}")


def write_df(
    con: duckdb.DuckDBPyConnection,
    table: str,
    frame: pd.DataFrame,
    mode: str = "append",
) -> None:
    """Safely write dataframe into DuckDB with validated identifiers and modes."""
    if table not in ALLOWED_TABLES:
        raise ValueError(f"Table name '{table}' is not in allowed table allowlist")

    if mode not in ALLOWED_MODES:
        raise ValueError(f"Write mode '{mode}' is not permitted (must be append, upsert, or replace)")

    if frame.empty:
        return

    con.register("incoming_frame", frame)
    try:
        if mode == "replace":
            con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM incoming_frame")
        elif mode == "upsert":
            con.execute(f"INSERT OR REPLACE INTO {table} SELECT * FROM incoming_frame")
        else:
            con.execute(f"INSERT INTO {table} SELECT * FROM incoming_frame")
    finally:
        con.unregister("incoming_frame")
