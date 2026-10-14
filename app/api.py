from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

import duckdb
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.settings import database_path, locations, thresholds

app = FastAPI(title="MY AirWatch", version="1.0.0", description="Read-only environmental intelligence API for configured Malaysian locations.", openapi_tags=[
 {"name":"System","description":"Service availability."},{"name":"Overview","description":"Current monitoring summary."},{"name":"Air quality","description":"Observed air-quality records and trends."},{"name":"Weather","description":"Weather observations."},{"name":"Episodes and alerts","description":"Configured threshold exceedances."},{"name":"Data health","description":"Source, coverage and pipeline quality."}])
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000","http://localhost:5173"], allow_credentials=False, allow_methods=["GET"], allow_headers=["*"])

State = Literal["healthy","degraded","stale","failed","unknown"]
class HealthResponse(BaseModel):
 status: State
 timestamp: datetime
class PipelineRun(BaseModel):
 run_id:str
 started_at:datetime|None=None
 finished_at:datetime|None=None
 status:str|None=None
 records_fetched:int=0
 records_rejected:int=0
 warning_count:int=0
 error_message:str|None=None
 duration_seconds:float|None=None
class LocationStatus(BaseModel):
 location_id:str
 location_name:str
 latitude:float|None=None
 longitude:float|None=None
 pm25:float|None=None
 pm10:float|None=None
 temperature_c:float|None=None
 precipitation_mm:float|None=None
 coverage_pct:float|None=None
 latest_observed_at:datetime|None=None
 freshness_hours:float|None=None
 status:str="unknown"
class OverviewResponse(BaseModel):
 generated_at:datetime
 state:State
 locations_monitored:int
 locations_reporting:int
 highest_pm25:float|None=None
 active_episodes:int
 sources_healthy:int
 sources_total:int
 last_successful_run:PipelineRun|None=None
 locations:list[LocationStatus]
class SourceHealth(BaseModel):
 source:str
 location_id:str|None=None
 checked_at:datetime|None=None
 status:str
 http_status:int|None=None
 records_received:int=0
 request_seconds:float|None=None
 error_message:str|None=None
class Coverage(BaseModel):
 location_id:str
 location_name:str
 coverage_pct:float|None=None
 latest_observed_at:datetime|None=None
 state:State
class DataHealthResponse(BaseModel):
 state:State
 evaluated_at:datetime
 pipeline_runs:list[PipelineRun]
 latest_successful_run:PipelineRun|None=None
 latest_run:PipelineRun|None=None
 sources:list[SourceHealth]
 stale_locations:list[str]
 coverage:list[Coverage]
 warnings:list[str]
class ModelEvaluation(BaseModel):
 model_status:str
 rows:int
 training_rows:int
 evaluation_rows:int
 accuracy:float|None=None
 f1:float|None=None
 split_day:str|None=None
 features:str
 target:str
 evaluation:str
 run_id:str|None=None
class AirQualityRecord(BaseModel):
 observed_at:datetime
 location_id:str
 location_name:str
 pollutant:str
 value:float
 unit:str
 source:str
class WeatherRecord(BaseModel):
 observed_at:datetime
 location_id:str
 location_name:str
 temperature_c:float|None=None
 humidity_pct:float|None=None
 precipitation_mm:float|None=None
 wind_speed_kmh:float|None=None
 wind_direction_deg:float|None=None
 pressure_hpa:float|None=None
 source:str
class Episode(BaseModel):
 episode_id:str
 location_id:str
 location_name:str|None=None
 started_at:datetime|None=None
 ended_at:datetime|None=None
 duration_hours:int
 peak_pm25:float
 severity:str
 is_active:bool=False
class Alert(BaseModel):
 alert_id:str
 alert_type:str
 location_id:str
 severity:str
 triggered_at:datetime
 metric_value:float|None=None
 threshold_value:float|None=None
 message:str

def _query(sql:str, params:list|None=None)->list[dict]:
 path=database_path()
 if not path.exists(): return []
 con=duckdb.connect(str(path),read_only=True)
 try:
  frame=con.execute(sql,params or []).df()
  if frame.empty:return []
  return json.loads(frame.to_json(orient="records",date_format="iso"))
 finally:con.close()

def _maybe(sql:str,params:list|None=None)->list[dict]:
 try:return _query(sql,params)
 except duckdb.Error:return []

def _run(row:dict|None)->dict|None:
 if not row:return None
 return {k:row.get(k) for k in ("run_id","started_at","finished_at","status","records_fetched","records_rejected","warning_count","error_message","duration_seconds")}

def _locations()->list[dict]:
 configured=locations()
 rows={r["location_id"]:r for r in _maybe("SELECT * FROM latest_location_status")}
 coverage_rows=_maybe("SELECT location_id,COUNT(DISTINCT date_trunc('hour',observed_at)) AS hours FROM air_quality_measurements WHERE observed_at >= CURRENT_TIMESTAMP - INTERVAL '24 hours' GROUP BY location_id")
 coverage_by_id={r["location_id"]:min(100.0,(r["hours"] or 0)/24*100) for r in coverage_rows}
 result=[]
 for loc in configured:
  r=rows.get(loc.id,{})
  observed=r.get("latest_observed_at") or r.get("observed_at")
  freshness=None
  if observed:
   try:freshness=max(0,(datetime.now(timezone.utc)-datetime.fromisoformat(str(observed).replace("Z","+00:00"))).total_seconds()/3600)
   except (ValueError,TypeError):pass
  state=r.get("status") or "unknown"
  if freshness is not None and freshness>float(thresholds().get("freshness",{}).get("stale_hours",6)):state="stale"
  result.append({"location_id":loc.id,"location_name":loc.name,"latitude":loc.latitude,"longitude":loc.longitude,"pm25":r.get("pm25"),"pm10":r.get("pm10"),"temperature_c":r.get("temperature_c"),"precipitation_mm":r.get("precipitation_mm"),"coverage_pct":coverage_by_id.get(loc.id),"latest_observed_at":observed,"freshness_hours":freshness,"status":state})
 return result

@app.get("/health",response_model=HealthResponse,tags=["System"])
@app.get("/api/v1/health",response_model=HealthResponse,tags=["System"])
def health():
 state:State="unknown"
 path=database_path()
 if path.exists():
  try:_query("SELECT 1");state="healthy"
  except Exception:state="failed"
 return {"status":state,"timestamp":datetime.now(timezone.utc)}

@app.get("/api/v1/locations",response_model=list[LocationStatus],tags=["Overview"])
def get_locations():return _locations()

@app.get("/api/v1/overview",response_model=OverviewResponse,tags=["Overview"])
def overview():
 locs=_locations();now=datetime.now(timezone.utc)
 reporting=[x for x in locs if x["latest_observed_at"] and x["status"]!="stale"]
 runs=_maybe("SELECT run_id,started_at,finished_at,status,records_fetched,records_rejected,warning_count,error_message,duration_seconds FROM pipeline_runs ORDER BY started_at DESC LIMIT 20")
 latest=runs[0] if runs else None
 good_runs=[r for r in runs if r.get("status")=="success"]
 source_rows=_maybe("SELECT source,status FROM source_health QUALIFY ROW_NUMBER() OVER(PARTITION BY source,location_id ORDER BY checked_at DESC)=1")
 healthy=sum(1 for s in source_rows if s.get("status")=="ok")
 bad=any(s.get("status") not in ("ok","success") for s in source_rows)
 episodes=_maybe("SELECT episode_id FROM pollution_episodes WHERE is_active = TRUE")
 state:State="unknown"
 if latest:
  state="healthy" if latest.get("status")=="success" and not bad and len(reporting)==len(locs) else ("stale" if not reporting else "degraded")
 elif reporting:state="degraded"
 values=[x["pm25"] for x in reporting if x["pm25"] is not None]
 return {"generated_at":now,"state":state,"locations_monitored":len(locs),"locations_reporting":len(reporting),"highest_pm25":max(values) if values else None,"active_episodes":len(episodes),"sources_healthy":healthy,"sources_total":len(source_rows),"last_successful_run":_run(good_runs[0]) if good_runs else None,"locations":locs}

@app.get("/api/v1/air-quality/latest",response_model=list[LocationStatus],tags=["Air quality"])
def air_latest():return _locations()

@app.get("/api/v1/air-quality/history",response_model=list[AirQualityRecord],tags=["Air quality"])
def air_history(location_id:str|None=None,pollutant:Literal["pm25","pm10","no2","o3","so2","co"]|None=None,days:int=Query(7,ge=1,le=365),limit:int=Query(5000,ge=1,le=20000)):
 clauses=["observed_at >= CURRENT_TIMESTAMP - (? * INTERVAL '1 day')"];params:list=[days]
 if location_id:clauses.append("location_id=?");params.append(location_id)
 if pollutant:clauses.append("pollutant=?");params.append(pollutant)
 params.append(limit)
 return _maybe(f"SELECT observed_at,location_id,location_name,pollutant,value,unit,source FROM air_quality_measurements WHERE {' AND '.join(clauses)} ORDER BY observed_at LIMIT ?",params)

@app.get("/api/v1/weather/latest",response_model=list[WeatherRecord],tags=["Weather"])
def weather_latest(location_id:str|None=None):
 where="WHERE location_id=?" if location_id else ""
 params=[location_id] if location_id else []
 return _maybe(f"SELECT * EXCLUDE(rn) FROM (SELECT *,ROW_NUMBER() OVER(PARTITION BY location_id ORDER BY observed_at DESC) rn FROM weather_measurements {where}) WHERE rn=1 ORDER BY location_name",params)

@app.get("/api/v1/episodes",response_model=list[Episode],tags=["Episodes and alerts"])
def get_episodes(location_id:str|None=None,limit:int=Query(200,ge=1,le=1000)):
 where="WHERE location_id=?" if location_id else ""
 params:list=([location_id] if location_id else [])+[limit]
 rows=_maybe(f"SELECT * FROM pollution_episodes {where} ORDER BY started_at DESC LIMIT ?",params)
 names={x.id:x.name for x in locations()}
 return [{**r,"location_name":names.get(r["location_id"])} for r in rows]

@app.get("/api/v1/alerts",response_model=list[Alert],tags=["Episodes and alerts"])
def get_alerts(limit:int=Query(100,ge=1,le=1000)):
 return _maybe("SELECT * FROM alerts ORDER BY triggered_at DESC LIMIT ?",[limit])

@app.get("/api/v1/model-evaluation",response_model=list[ModelEvaluation],tags=["Data health"])
def model_evaluation():
 return _maybe("SELECT * FROM model_evaluation")

@app.get("/api/v1/pipeline/runs",response_model=list[PipelineRun],tags=["Data health"])
def pipeline_runs(limit:int=Query(50,ge=1,le=500)):
 return _maybe("SELECT run_id,started_at,finished_at,status,records_fetched,records_rejected,warning_count,error_message,duration_seconds FROM pipeline_runs ORDER BY started_at DESC LIMIT ?",[limit])

@app.get("/api/v1/data-health",response_model=DataHealthResponse,tags=["Data health"])
def data_health():
 now=datetime.now(timezone.utc);locs=_locations()
 runs=_maybe("SELECT run_id,started_at,finished_at,status,records_fetched,records_rejected,warning_count,error_message,duration_seconds FROM pipeline_runs ORDER BY started_at DESC LIMIT 50")
 good=[r for r in runs if r.get("status")=="success"]
 sources=_maybe("SELECT source,location_id,checked_at,status,http_status,records_received,request_seconds,error_message FROM source_health QUALIFY ROW_NUMBER() OVER(PARTITION BY source,location_id ORDER BY checked_at DESC)=1 ORDER BY source,location_id")
 coverage=[{"location_id":x["location_id"],"location_name":x["location_name"],"coverage_pct":x["coverage_pct"],"latest_observed_at":x["latest_observed_at"],"state":x["status"] if x["status"] in ("stale","unknown") else ("healthy" if (x["coverage_pct"] or 0)>=75 else "degraded")} for x in locs]
 stale=[x["location_id"] for x in locs if x["status"]=="stale"]
 warning=[]
 if not runs:warning.append("No pipeline run has been recorded.")
 if any(x["status"]=="error" for x in sources):warning.append("One or more source checks failed; inspect the source status list.")
 if stale:warning.append(f"{len(stale)} configured location(s) have observations older than the freshness threshold.")
 if good and good[0].get("warning_count"):warning.append(f"Latest successful run recorded {good[0]['warning_count']} validation warning(s).")
 state:State="unknown"
 if runs:
  latest=runs[0];state="failed" if latest.get("status")=="failed" else "stale" if stale and not any(x["latest_observed_at"] for x in locs) else "degraded" if warning or latest.get("status")!="success" else "healthy"
 return {"state":state,"evaluated_at":now,"latest_successful_run":_run(good[0]) if good else None,"latest_run":_run(runs[0]) if runs else None,"sources":sources,"stale_locations":stale,"coverage":coverage,"warnings":warning,"pipeline_runs":[_run(r) for r in runs[:10]]}
