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

Bronze preserves complete successful response payloads plus request metadata. Silver tables hold normalized data and source health in DuckDB. Gold data is materialized in DuckDB and exported as CSV for inspection.

## Trust and limits

Timestamps in the warehouse are UTC. Coverage counts hourly observations against 24 expected observations per UTC day, so partial days are lower. Weather correlations are descriptive Spearman associations, not causal findings. Model output is not currently a dashboard forecast.
