# Architecture

```text
Open-Meteo public air-quality + weather APIs
              │ bounded retry requests per configured location
              ▼
Bronze JSON: source payloads partitioned by source / ingestion date / run ID
              ▼
Silver DuckDB: UTC normalized pollutant, weather, source-health and run tables
              ▼
Gold DuckDB: latest status, daily summaries, coverage, episodes, alerts,
             descriptive weather associations
              ▼
FastAPI Pydantic API (/api/v1) ── React TypeScript dashboard
```

## Source behavior

Open-Meteo is the default public source and does not require a private key. Each adapter records a run ID, location, request time, HTTP status, duration, record count and safe error string. HTTP calls use bounded retries with exponential backoff. OpenAQ is not implemented as an active adapter.

## Storage layers

Bronze preserves complete successful response payloads plus request metadata. Silver tables hold normalized data and source health in DuckDB. Gold data is materialized in DuckDB and exported as CSV for inspection. Gold weather context is attached to air-quality observations with a nearest-no-later-than 90-minute tolerance (`merge_asof`); observations without a weather match within tolerance carry no weather fields.

## Publishing (production)

Production is static: a scheduled GitHub Actions workflow
(`.github/workflows/pipeline.yml`) runs the ingestion/Gold pipeline and then
`python -m src.pipeline.export_snapshots`, which calls the FastAPI derivation
functions directly and writes API-shaped JSON snapshots to
`frontend/public/data/snapshots/`. Committing refreshed snapshots triggers a
Vercel redeploy of the static frontend, which reads snapshots same-origin when
no live API origin is configured. The live FastAPI server remains the local
development and Docker path.

## Trust and limits

Timestamps in the warehouse are UTC. Two distinct coverage metrics exist and must not be conflated: Gold `sensor_quality_daily.coverage_pct` compares received readings per UTC calendar day against 24 expected hourly readings (partial current day prorated), while the API-served per-location `coverage_pct` is a trailing-24-hour completeness figure computed from Silver at request time. Weather correlations are descriptive Spearman associations, not causal findings. Model output is not currently a dashboard forecast.
