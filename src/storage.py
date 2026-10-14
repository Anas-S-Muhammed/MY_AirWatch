import duckdb

from .settings import ROOT, database_path

SCHEMA = (ROOT / "db/schema.sql").read_text(encoding="utf-8")


def connect():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    con.execute("ALTER TABLE pipeline_runs ADD COLUMN IF NOT EXISTS duration_seconds DOUBLE")
    return con


def write_df(con, table, frame, mode="append"):
    # Table names and write modes are internal constants, never request parameters.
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
