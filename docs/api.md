# API contract

FastAPI exposes read-only Pydantic response models under `/api/v1`. Dashboard
data is served only by versioned endpoints. In production/staging
(`APP_ENV=production|staging`) the interactive docs are disabled
(`/docs`, `/redoc`, `/openapi.json` return 404); locally they are available.

## System routes

- `GET /health/live` — process liveness only (`{"status": "alive"}`).
- `GET /health/ready` — warehouse readiness: `200 {"status": "ready"}` when the
  DuckDB file exists and a `SELECT 1` succeeds, otherwise `503`
  `{"status": "not_ready", "detail": ...}` (no filesystem path is disclosed).
- `GET /health` and `GET /api/v1/health` — compatibility aliases returning
  `{"status": "healthy"|"unknown"|"failed", "timestamp": ...}`. The HTTP status
  is `200` only when healthy; `unknown` (warehouse missing) and `failed`
  (warehouse unreadable) return `503`.

## Routes

- `GET /api/v1/health`
- `GET /api/v1/locations`
- `GET /api/v1/overview` — includes `thresholds` (the configured
  `config/thresholds.yml` bands) so clients classify with backend values.
- `GET /api/v1/air-quality/latest`
- `GET /api/v1/air-quality/history?location_id=&pollutant=&days=7&limit=5000`
- `GET /api/v1/weather/latest?location_id=&limit=100`
- `GET /api/v1/episodes?location_id=&limit=200`
- `GET /api/v1/alerts?limit=100`
- `GET /api/v1/data-health`
- `GET /api/v1/model-evaluation`
- `GET /api/v1/pipeline/runs?limit=50`

History days are constrained to 1–365, limits are bounded (1–5000 for history),
and pollutant values are enumerated. Times serialize in ISO 8601 UTC. Location
filters are parameterized (`location_id` must match
`^[A-Za-z0-9_-]{1,64}$`). The service does not return local database paths.

Responses carry `X-Request-ID`, `X-Content-Type-Options: nosniff`,
`X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy` and a
`default-src 'none'` CSP. Unhandled errors return
`500 {"detail": "An internal server error occurred.", "code": "internal_server_error", "request_id": ...}`;
framework validation errors use FastAPI's default `422` envelope.

CORS permits local Vite origins on ports 3000 and 5173 in development; in
production/staging `CORS_ALLOWED_ORIGINS` must be set explicitly (wildcard is
rejected). There is no authentication: the API is read-only and serves public
environmental data. The endpoints use stable empty arrays when a mart is not
materialized; health reports `unknown` when no warehouse is present.

## Production snapshots

The deployed frontend normally does not call this API. The scheduled pipeline
workflow runs the same derivation functions via
`python -m src.pipeline.export_snapshots` and publishes JSON to
`frontend/public/data/snapshots/` (overview, data-health, episodes,
model-evaluation, weather-latest, per-location history, manifest), which the
frontend reads same-origin in snapshot mode. Responses are therefore identical
in shape to the endpoints above.
