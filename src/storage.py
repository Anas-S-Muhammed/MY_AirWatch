from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import duckdb
import pandas as pd

from .settings import ROOT, database_path

log = logging.getLogger("my_airwatch.storage")

CURRENT_SCHEMA_VERSION = 3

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

UPSERT_KEYS: dict[str, tuple[str, ...]] = {
    "air_quality_measurements": ("observed_at", "location_id", "pollutant", "source", "sensor_id"),
    "weather_measurements": ("observed_at", "location_id", "source"),
    "pipeline_runs": ("run_id",),
}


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

    if current_ver < 3:
        log.info("Applying schema version 3: gold reconciliation and silver key NOT NULL")
        if _table_exists(con, "alerts"):
            con.execute("ALTER TABLE alerts ADD COLUMN IF NOT EXISTS run_id VARCHAR")
        if _table_exists(con, "weather_association"):
            con.execute("ALTER TABLE weather_association ADD COLUMN IF NOT EXISTS run_id VARCHAR")
        if _table_exists(con, "pollution_episodes"):
            con.execute("ALTER TABLE pollution_episodes ADD COLUMN IF NOT EXISTS observation_count BIGINT")
            con.execute("ALTER TABLE pollution_episodes ADD COLUMN IF NOT EXISTS elapsed_hours BIGINT")
        for table, columns in (
            ("air_quality_measurements", ["observed_at", "location_id", "pollutant", "source", "sensor_id"]),
            ("weather_measurements", ["observed_at", "location_id", "source"]),
        ):
            if _table_exists(con, table):
                for column in columns:
                    _try_set_not_null(con, table, column)
        con.execute(
            "INSERT OR REPLACE INTO schema_migrations (version, applied_at, description) VALUES (?, ?, ?)",
            [3, datetime.now(timezone.utc), "Gold run_id/column reconciliation; silver key NOT NULL where clean"],
        )
        current_ver = 3


def _table_exists(con: duckdb.DuckDBPyConnection, table: str) -> bool:
    row = con.execute(
        "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = ?", [table]
    ).fetchone()
    return bool(row and row[0] > 0)


def _try_set_not_null(con: duckdb.DuckDBPyConnection, table: str, column: str) -> None:
    """Set NOT NULL only when the column currently has no NULLs; never fail migration."""
    try:
        nulls = con.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL").fetchone()[0]
        if nulls:
            log.warning("Skipping NOT NULL on %s.%s: %s NULL row(s) present", table, column, nulls)
            return
        con.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET NOT NULL")
    except duckdb.Error as exc:
        log.warning("Could not set NOT NULL on %s.%s: %s", table, column, type(exc).__name__)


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
            return

        table_columns = [
            row[0]
            for row in con.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = ? ORDER BY ordinal_position",
                [table],
            ).fetchall()
        ]
        insert_columns = [c for c in table_columns if c in frame.columns]
        if not insert_columns:
            raise ValueError(f"Frame has no columns in common with table '{table}'")
        unknown = [c for c in frame.columns if c not in table_columns]
        if unknown:
            raise ValueError(f"Frame columns not present in table '{table}': {unknown}")
        column_list = ", ".join(insert_columns)
        select_list = ", ".join(f"incoming_frame.{c}" for c in insert_columns)

        if mode == "upsert":
            keys = UPSERT_KEYS.get(table)
            if keys and all(k in insert_columns for k in keys):
                condition = " AND ".join(f"{table}.{k} = incoming_frame.{k}" for k in keys)
                con.execute(f"DELETE FROM {table} USING incoming_frame WHERE {condition}")
            con.execute(f"INSERT INTO {table} ({column_list}) SELECT {select_list} FROM incoming_frame")
        else:
            con.execute(f"INSERT INTO {table} ({column_list}) SELECT {select_list} FROM incoming_frame")
    finally:
        con.unregister("incoming_frame")
