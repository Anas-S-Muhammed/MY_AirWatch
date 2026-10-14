from pathlib import Path
import duckdb
from .settings import ROOT, database_path

SCHEMA = (ROOT / "db/schema.sql").read_text()

def connect():
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path))
    con.execute(SCHEMA)
    return con

def write_df(con, table, df, mode="append"):
    con.register("incoming_df", df)
    if mode == "replace":
        con.execute(f"CREATE OR REPLACE TABLE {table} AS SELECT * FROM incoming_df")
    else:
        con.execute(f"INSERT INTO {table} SELECT * FROM incoming_df")
    con.unregister("incoming_df")
