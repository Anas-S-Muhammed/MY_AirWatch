# API contract

FastAPI exposes read-only Pydantic response models under `/api/v1`. The legacy `GET /health` path remains as a compatibility alias; dashboard data is served only by versioned endpoints. OpenAPI is available at `/docs`.

## Routes

- `GET /api/v1/health`
- `GET /api/v1/locations`
- `GET /api/v1/overview`
- `GET /api/v1/air-quality/latest`
- `GET /api/v1/air-quality/history?location_id=&pollutant=&days=7&limit=5000`
- `GET /api/v1/weather/latest?location_id=`
- `GET /api/v1/episodes?location_id=&limit=200`
- `GET /api/v1/alerts?limit=100`
- `GET /api/v1/data-health`
- GET /api/v1/model-evaluation
- `GET /api/v1/pipeline/runs?limit=50`

History days are constrained to 1–365, limits are bounded, and pollutant values are enumerated. Times serialize in ISO 8601 UTC. Location filters are parameterized. The service does not return local database paths.

CORS permits local Vite origins on ports 3000 and 5173. Change the allowlist explicitly when adding a local UI origin. The endpoints use stable empty arrays when a mart is not materialized; health returns unknown if no warehouse is present.
