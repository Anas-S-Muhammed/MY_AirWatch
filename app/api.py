from pathlib import Path
import duckdb
from fastapi import FastAPI, Query
from src.settings import database_path

app=FastAPI(title="MY AirWatch API", version="0.1.0")

def query(sql, params=None):
    con=duckdb.connect(str(database_path()), read_only=True)
    try: return con.execute(sql, params or []).df().to_dict(orient="records")
    finally: con.close()

@app.get("/health")
def health():
    try: return {"status":"ok", "database":str(database_path()), "latest_run":query("SELECT * FROM pipeline_runs ORDER BY started_at DESC LIMIT 1")}
    except Exception as exc: return {"status":"degraded", "error":str(exc)}

@app.get("/locations")
def locations(): return query("SELECT DISTINCT location_id, location_name, latitude, longitude FROM air_quality_measurements ORDER BY location_name")

@app.get("/air-quality/latest")
def latest(): return query("SELECT * FROM latest_location_status ORDER BY location_name")

@app.get("/air-quality/daily")
def daily(location_id: str|None=None, limit: int=500):
    if location_id: return query("SELECT * FROM daily_location_summary WHERE location_id=? ORDER BY day DESC LIMIT ?", [location_id,limit])
    return query("SELECT * FROM daily_location_summary ORDER BY day DESC LIMIT ?", [limit])

@app.get("/alerts")
def alerts(limit: int=100): return query("SELECT * FROM alerts ORDER BY triggered_at DESC LIMIT ?", [limit])
