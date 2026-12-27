from __future__ import annotations

import json
import logging
import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

import duckdb
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.ingestion.http import sanitize_message
from src.settings import (
    app_env,
    cors_allowed_origins,
    database_path,
    locations,
    thresholds,
)

log = logging.getLogger("my_airwatch.api")

_IN_PROD = app_env() in ("production", "staging")

app = FastAPI(
    title="MY AirWatch",
    version="1.0.0",
    description="Read-only environmental intelligence API for configured Malaysian locations.",
    docs_url=None if _IN_PROD else "/docs",
    redoc_url=None if _IN_PROD else "/redoc",
    openapi_url=None if _IN_PROD else "/openapi.json",
    openapi_tags=[
        {"name": "System", "description": "Service availability and health diagnostics."},
        {"name": "Overview", "description": "Current monitoring summary."},
        {"name": "Air quality", "description": "Observed air-quality records and trends."},
        {"name": "Weather", "description": "Weather observations."},
        {"name": "Episodes and alerts", "description": "Configured threshold exceedances."},
        {"name": "Data health", "description": "Source, coverage and pipeline quality."},
    ],
)

# CORS setup with validated origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "OPTIONS", "HEAD"],
    allow_headers=["Accept", "Content-Type", "X-Request-ID"],
)


@app.middleware("http")
async def structured_logging_middleware(request: Request, call_next):
    client_request_id = request.headers.get("X-Request-ID") or ""
    request_id = client_request_id if re.match(r"^[A-Za-z0-9\-_]{1,64}$", client_request_id) else str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()

    def _headers(response: Response) -> Response:
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response

    try:
        response: Response = await call_next(request)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        _headers(response)
        # Structured log entry without sensitive data
        log.info(
            "request_completed: id=%s method=%s path=%s status=%d duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            response.status_code,
            elapsed_ms,
        )
        return response
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        log.exception(
            "unhandled_exception: id=%s method=%s path=%s error=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            type(exc).__name__,
            elapsed_ms,
        )
        # Safe error payload preventing stack/path/secret disclosure
        return _headers(Response(
            content=json.dumps({
                "detail": "An internal server error occurred.",
                "code": "internal_server_error",
                "request_id": request_id,
            }),
            status_code=500,
            media_type="application/json",
        ))


class HealthResponse(BaseModel):
    status: str
    timestamp: datetime
    detail: str | None = None


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready", "degraded", "failed"]
    timestamp: datetime
    detail: str | None = None
    warehouse_initialized: bool = False


class PipelineRun(BaseModel):
    run_id: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    status: str | None = None
    records_fetched: int = 0
    records_rejected: int = 0
    warning_count: int = 0
    error_message: str | None = None
    duration_seconds: float | None = None


class LocationStatus(BaseModel):
    location_id: str
    location_name: str
    latitude: float | None = None
    longitude: float | None = None
    pm25: float | None = None
    pm10: float | None = None
    temperature_c: float | None = None
    precipitation_mm: float | None = None
    coverage_pct: float | None = None
    latest_observed_at: datetime | None = None
    freshness_hours: float | None = None
    status: str = "unknown"


class OverviewResponse(BaseModel):
    generated_at: datetime
    state: str
    locations_monitored: int
    locations_reporting: int
    highest_pm25: float | None = None
    active_episodes: int
    sources_healthy: int
    sources_total: int
    last_successful_run: PipelineRun | None = None
    locations: list[LocationStatus]
    thresholds: dict[str, Any] = {}


class SourceHealth(BaseModel):
    source: str
    location_id: str | None = None
    checked_at: datetime | None = None
    status: str
    http_status: int | None = None
    records_received: int = 0
    request_seconds: float | None = None
    error_message: str | None = None


class Coverage(BaseModel):
    location_id: str
    location_name: str
    coverage_pct: float | None = None
    latest_observed_at: datetime | None = None
    state: str


class DataHealthResponse(BaseModel):
    state: str
    evaluated_at: datetime
    pipeline_runs: list[PipelineRun]
    latest_successful_run: PipelineRun | None = None
    latest_run: PipelineRun | None = None
    sources: list[SourceHealth]
    stale_locations: list[str]
    coverage: list[Coverage]
    warnings: list[str]


class ModelEvaluation(BaseModel):
    model_status: str
    rows: int
    training_rows: int
    evaluation_rows: int
    accuracy: float | None = None
    f1: float | None = None
    split_day: str | None = None
    features: str
    target: str
    evaluation: str
    run_id: str | None = None


class AirQualityRecord(BaseModel):
    observed_at: datetime | None = None
    location_id: str
    location_name: str
    pollutant: str
    value: float | None = None
    unit: str
    source: str | None = None


class WeatherRecord(BaseModel):
    observed_at: datetime | None = None
    location_id: str
    location_name: str
    temperature_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    wind_speed_kmh: float | None = None
    wind_direction_deg: float | None = None
    pressure_hpa: float | None = None
    source: str | None = None


class Episode(BaseModel):
    episode_id: str
    location_id: str
    location_name: str | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_hours: int
    observation_count: int | None = None
    elapsed_hours: int | None = None
    peak_pm25: float
    severity: str
    is_active: bool = False


class Alert(BaseModel):
    alert_id: str
    alert_type: str
    location_id: str
    severity: str
    triggered_at: datetime
    metric_value: float | None = None
    threshold_value: float | None = None
    message: str


def _validate_location_id_input(loc_id: str | None) -> str | None:
    if loc_id is None:
        return None
    loc_id = loc_id.strip()
    if not re.match(r"^[a-zA-Z0-9_\-]{1,64}$", loc_id):
        raise HTTPException(status_code=400, detail="Invalid location_id format")
    return loc_id


def _query(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    path = database_path()
    if not path.exists():
        return []
    con = duckdb.connect(str(path), read_only=True)
    try:
        frame = con.execute(sql, params or []).df()
        if frame.empty:
            return []
        return json.loads(frame.to_json(orient="records", date_format="iso"))
    finally:
        con.close()


def _safe_query(sql: str, params: list[Any] | None = None, table_required: bool = True) -> list[dict[str, Any]]:
    """Execute query with database error distinguishing from clean empty results."""
    path = database_path()
    if not path.exists():
        return []
    try:
        return _query(sql, params)
    except duckdb.CatalogException as cat_exc:
        # Table not yet created in freshly initialized empty warehouse
        log.warning("Table not found in query: %s", type(cat_exc).__name__)
        return []
    except duckdb.Error as exc:
        cid = str(uuid.uuid4())
        log.exception("Database query failed [cid=%s]", cid)
        raise HTTPException(
            status_code=500,
            detail={
                "detail": "A database error occurred while querying environmental data.",
                "code": "query_error",
                "correlation_id": cid,
            },
        ) from exc


def _maybe(sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
    return _safe_query(sql, params)


def _sanitize_err(msg: Any) -> str | None:
    if not msg:
        return None
    return sanitize_message(str(msg))


def _run(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None
    return {
        "run_id": row.get("run_id"),
        "started_at": row.get("started_at"),
        "finished_at": row.get("finished_at"),
        "status": row.get("status"),
        "records_fetched": row.get("records_fetched", 0),
        "records_rejected": row.get("records_rejected", 0),
        "warning_count": row.get("warning_count", 0),
        "error_message": _sanitize_err(row.get("error_message")),
        "duration_seconds": row.get("duration_seconds"),
    }


def _locations() -> list[dict[str, Any]]:
    configured = locations()
    rows = {r["location_id"]: r for r in _maybe("SELECT * FROM latest_location_status")}
    coverage_rows = _maybe(
        "SELECT location_id, COUNT(DISTINCT date_trunc('hour', observed_at)) AS hours "
        "FROM air_quality_measurements "
        "WHERE observed_at >= CURRENT_TIMESTAMP - INTERVAL '24 hours' "
        "GROUP BY location_id"
    )
    coverage_by_id = {
        r["location_id"]: min(100.0, (r["hours"] or 0) / 24 * 100) for r in coverage_rows
    }
    stale_hours = float(thresholds().get("freshness", {}).get("stale_hours", 6))
    result: list[dict[str, Any]] = []
    for loc in configured:
        r = rows.get(loc.id, {})
        observed = r.get("latest_observed_at") or r.get("observed_at")
        freshness = _calc_freshness(observed)
        state = r.get("status") or "unknown"
        if freshness is not None and freshness > stale_hours:
            state = "stale"
        result.append({
            "location_id": loc.id,
            "location_name": loc.name,
            "latitude": loc.latitude,
            "longitude": loc.longitude,
            "pm25": r.get("pm25"),
            "pm10": r.get("pm10"),
            "temperature_c": r.get("temperature_c"),
            "precipitation_mm": r.get("precipitation_mm"),
            "coverage_pct": coverage_by_id.get(loc.id),
            "latest_observed_at": observed,
            "freshness_hours": freshness,
            "status": state,
        })
    return result


def _calc_freshness(observed: Any) -> float | None:
    if not observed:
        return None
    try:
        return max(
            0.0,
            (
                datetime.now(timezone.utc)
                - datetime.fromisoformat(str(observed).replace("Z", "+00:00"))
            ).total_seconds()
            / 3600,
        )
    except (ValueError, TypeError):
        return None


def _health_state(path_exists: bool) -> str:
    if not path_exists:
        return "unknown"
    try:
        _query("SELECT 1")
        return "healthy"
    except Exception as exc:  # noqa: BLE001 - health check must report failed on any error
        log.warning("Health check query failed: %s", type(exc).__name__)
        return "failed"


@app.get("/health/live", response_model=HealthResponse, tags=["System"])
def liveness() -> dict[str, Any]:
    """Liveness probe: verifies process is running and responding to requests."""
    return {"status": "alive", "timestamp": datetime.now(timezone.utc)}


@app.get("/health/ready", response_model=ReadinessResponse, tags=["System"])
def readiness(response: Response) -> dict[str, Any]:
    """Readiness probe: verifies database existence, schema and query readiness."""
    now = datetime.now(timezone.utc)
    path = database_path()
    if not path.exists():
        response.status_code = 503
        return {
            "status": "not_ready",
            "timestamp": now,
            "detail": "Warehouse database is not initialized. Run the pipeline to populate data.",
            "warehouse_initialized": False,
        }

    try:
        con = duckdb.connect(str(path), read_only=True)
        try:
            con.execute("SELECT 1").fetchall()
            # Check if migrations table or pipeline runs exists
            has_runs = con.execute(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'pipeline_runs'"
            ).fetchone()[0] > 0
        finally:
            con.close()

        if not has_runs:
            response.status_code = 503
            return {
                "status": "not_ready",
                "timestamp": now,
                "detail": "Warehouse schema exists but pipeline runs table is missing.",
                "warehouse_initialized": False,
            }

        return {
            "status": "ready",
            "timestamp": now,
            "detail": "Database connection and schema verified.",
            "warehouse_initialized": True,
        }
    except Exception as exc:  # noqa: BLE001
        log.warning("Readiness probe check failed: %s", type(exc).__name__)
        response.status_code = 503
        return {
            "status": "failed",
            "timestamp": now,
            "detail": "Database connection failed.",
            "warehouse_initialized": False,
        }


@app.get("/health", response_model=HealthResponse, tags=["System"])
@app.get("/api/v1/health", response_model=HealthResponse, tags=["System"])
def health(response: Response) -> dict[str, Any]:
    path = database_path()
    state = _health_state(path.exists())
    if state != "healthy":
        response.status_code = 503
    return {"status": state, "timestamp": datetime.now(timezone.utc)}


@app.get("/api/v1/locations", response_model=list[LocationStatus], tags=["Overview"])
def get_locations() -> list[dict[str, Any]]:
    return _locations()


@app.get("/api/v1/overview", response_model=OverviewResponse, tags=["Overview"])
def overview() -> dict[str, Any]:
    locs = _locations()
    now = datetime.now(timezone.utc)
    reporting = [x for x in locs if x["latest_observed_at"] and x["status"] != "stale"]
    runs = _maybe(
        "SELECT run_id, started_at, finished_at, status, records_fetched, "
        "records_rejected, warning_count, error_message, duration_seconds "
        "FROM pipeline_runs ORDER BY started_at DESC LIMIT 20"
    )
    latest = runs[0] if runs else None
    good_runs = [r for r in runs if r.get("status") == "success"]
    source_rows = _maybe(
        "SELECT source, location_id, status FROM source_health "
        "QUALIFY ROW_NUMBER() OVER (PARTITION BY source, location_id "
        "ORDER BY checked_at DESC) = 1"
    )
    healthy = sum(1 for s in source_rows if s.get("status") == "ok")
    bad = any(s.get("status") not in ("ok", "success") for s in source_rows)
    episodes = _maybe("SELECT episode_id FROM pollution_episodes WHERE is_active = TRUE")
    state = _derive_overview_state(latest=latest, reporting=reporting, locs=locs, bad=bad)
    values = [x["pm25"] for x in reporting if x["pm25"] is not None]
    return {
        "generated_at": now,
        "state": state,
        "locations_monitored": len(locs),
        "locations_reporting": len(reporting),
        "highest_pm25": max(values) if values else None,
        "active_episodes": len(episodes),
        "sources_healthy": healthy,
        "sources_total": len(source_rows),
        "last_successful_run": _run(good_runs[0]) if good_runs else None,
        "locations": locs,
        "thresholds": thresholds(),
    }


def _derive_overview_state(
    latest: dict[str, Any] | None,
    reporting: list[dict[str, Any]],
    locs: list[dict[str, Any]],
    bad: bool,
) -> str:
    if latest:
        if latest.get("status") == "success" and not bad and len(reporting) == len(locs):
            return "healthy"
        if not reporting:
            return "stale"
        return "degraded"
    if reporting:
        return "degraded"
    return "unknown"


@app.get("/api/v1/air-quality/latest", response_model=list[LocationStatus], tags=["Air quality"])
def air_latest() -> list[dict[str, Any]]:
    return _locations()


@app.get("/api/v1/air-quality/history", response_model=list[AirQualityRecord], tags=["Air quality"])
def air_history(
    location_id: str | None = None,
    pollutant: Literal["pm25", "pm10", "no2", "o3", "so2", "co"] | None = None,
    days: int = Query(7, ge=1, le=365),
    limit: int = Query(5000, ge=1, le=20000),
) -> list[dict[str, Any]]:
    loc_id = _validate_location_id_input(location_id)
    clauses = ["observed_at >= CURRENT_TIMESTAMP - (? * INTERVAL '1 day')", "value IS NOT NULL"]
    params: list[Any] = [days]
    if loc_id:
        clauses.append("location_id = ?")
        params.append(loc_id)
    if pollutant:
        clauses.append("pollutant = ?")
        params.append(pollutant)
    params.append(limit)
    sql = (
        "SELECT observed_at, location_id, location_name, pollutant, value, unit, "
        "source FROM (SELECT observed_at, location_id, location_name, pollutant, value, unit, "
        "source FROM air_quality_measurements "
        f"WHERE {' AND '.join(clauses)} ORDER BY observed_at DESC LIMIT ?) ORDER BY observed_at"
    )
    return _maybe(sql, params)


@app.get("/api/v1/weather/latest", response_model=list[WeatherRecord], tags=["Weather"])
def weather_latest(
    location_id: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    loc_id = _validate_location_id_input(location_id)
    where = "WHERE location_id = ?" if loc_id else ""
    params: list[Any] = ([loc_id] if loc_id else []) + [limit]
    sql = (
        "SELECT * EXCLUDE (rn) FROM ("
        "SELECT *, ROW_NUMBER() OVER (PARTITION BY location_id ORDER BY observed_at DESC) AS rn "
        f"FROM weather_measurements {where}) WHERE rn = 1 ORDER BY location_name LIMIT ?"
    )
    return _maybe(sql, params)


@app.get("/api/v1/weather/history", response_model=list[WeatherRecord], tags=["Weather"])
def weather_history(
    location_id: str | None = None,
    days: int = Query(7, ge=1, le=365),
    limit: int = Query(5000, ge=1, le=20000),
) -> list[dict[str, Any]]:
    loc_id = _validate_location_id_input(location_id)
    clauses = ["observed_at >= CURRENT_TIMESTAMP - (? * INTERVAL '1 day')"]
    params: list[Any] = [days]
    if loc_id:
        clauses.append("location_id = ?")
        params.append(loc_id)
    params.append(limit)
    sql = (
        "SELECT * FROM (SELECT * FROM weather_measurements "
        f"WHERE {' AND '.join(clauses)} ORDER BY observed_at DESC LIMIT ?) ORDER BY observed_at"
    )
    return _maybe(sql, params)


@app.get("/api/v1/episodes", response_model=list[Episode], tags=["Episodes and alerts"])
def get_episodes(
    location_id: str | None = None,
    limit: int = Query(200, ge=1, le=10000),
) -> list[dict[str, Any]]:
    loc_id = _validate_location_id_input(location_id)
    where = "WHERE location_id = ?" if loc_id else ""
    params: list[Any] = ([loc_id] if loc_id else []) + [limit]
    sql = (
        "SELECT episode_id, location_id, started_at, ended_at, "
        "duration_hours, observation_count, elapsed_hours, peak_pm25, severity, is_active "
        f"FROM pollution_episodes {where} ORDER BY started_at DESC LIMIT ?"
    )
    rows = _maybe(sql, params)
    names = {x.id: x.name for x in locations()}
    return [{**r, "location_name": names.get(r["location_id"])} for r in rows]


@app.get("/api/v1/alerts", response_model=list[Alert], tags=["Episodes and alerts"])
def get_alerts(limit: int = Query(100, ge=1, le=1000)) -> list[dict[str, Any]]:
    return _maybe(
        "SELECT alert_id, alert_type, location_id, severity, "
        "triggered_at, metric_value, threshold_value, message "
        "FROM alerts ORDER BY triggered_at DESC LIMIT ?",
        [limit],
    )


@app.get("/api/v1/model-evaluation", response_model=list[ModelEvaluation], tags=["Data health"])
def model_evaluation() -> list[dict[str, Any]]:
    return _maybe(
        "SELECT model_status, rows, training_rows, evaluation_rows, "
        "accuracy, f1, split_day, features, target, evaluation, run_id "
        "FROM model_evaluation LIMIT 100"
    )


@app.get("/api/v1/pipeline/runs", response_model=list[PipelineRun], tags=["Data health"])
def pipeline_runs(limit: int = Query(50, ge=1, le=500)) -> list[dict[str, Any]]:
    rows = _maybe(
        "SELECT run_id, started_at, finished_at, status, records_fetched, "
        "records_rejected, warning_count, error_message, duration_seconds "
        "FROM pipeline_runs ORDER BY started_at DESC LIMIT ?",
        [limit],
    )
    return [_run(r) for r in rows if r]


@app.get("/api/v1/data-health", response_model=DataHealthResponse, tags=["Data health"])
def data_health() -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    locs = _locations()
    runs = _maybe(
        "SELECT run_id, started_at, finished_at, status, records_fetched, "
        "records_rejected, warning_count, error_message, duration_seconds "
        "FROM pipeline_runs ORDER BY started_at DESC LIMIT 50"
    )
    good = [r for r in runs if r.get("status") == "success"]
    sources = _maybe(
        "SELECT source, location_id, checked_at, status, http_status, "
        "records_received, request_seconds, error_message "
        "FROM source_health QUALIFY ROW_NUMBER() OVER (PARTITION BY source, location_id "
        "ORDER BY checked_at DESC) = 1 ORDER BY source, location_id"
    )
    # Sanitize source health error messages
    for s in sources:
        if s.get("error_message"):
            s["error_message"] = _sanitize_err(s["error_message"])

    coverage = [
        {
            "location_id": x["location_id"],
            "location_name": x["location_name"],
            "coverage_pct": x["coverage_pct"],
            "latest_observed_at": x["latest_observed_at"],
            "state": (
                x["status"]
                if x["status"] in ("stale", "unknown")
                else ("healthy" if (x["coverage_pct"] or 0) >= 75 else "degraded")
            ),
        }
        for x in locs
    ]
    stale = [x["location_id"] for x in locs if x["status"] == "stale"]
    warnings = _derive_health_warnings(runs, sources, stale, good)
    state = _derive_health_state(runs, stale, locs, warnings)
    return {
        "state": state,
        "evaluated_at": now,
        "latest_successful_run": _run(good[0]) if good else None,
        "latest_run": _run(runs[0]) if runs else None,
        "sources": sources,
        "stale_locations": stale,
        "coverage": coverage,
        "warnings": warnings,
        "pipeline_runs": [_run(r) for r in runs[:10]],
    }


def _derive_health_warnings(
    runs: list[dict[str, Any]],
    sources: list[dict[str, Any]],
    stale: list[str],
    good: list[dict[str, Any]],
) -> list[str]:
    warnings: list[str] = []
    if not runs:
        warnings.append("No pipeline run has been recorded.")
    if any(x["status"] == "error" for x in sources):
        warnings.append("One or more source checks failed; inspect the source status list.")
    if stale:
        warnings.append(
            f"{len(stale)} configured location(s) have observations older than the freshness threshold."
        )
    if good and good[0].get("warning_count"):
        warnings.append(
            f"Latest successful run recorded {good[0]['warning_count']} validation warning(s)."
        )
    return warnings


def _derive_health_state(
    runs: list[dict[str, Any]],
    stale: list[str],
    locs: list[dict[str, Any]],
    warnings: list[str],
) -> str:
    if not runs:
        return "unknown"
    latest = runs[0]
    if latest.get("status") == "failed":
        return "failed"
    if stale and not any(x["latest_observed_at"] for x in locs):
        return "stale"
    if warnings or latest.get("status") != "success":
        return "degraded"
    return "healthy"
