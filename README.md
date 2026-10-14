# MY AirWatch

## Malaysia Air Quality and Weather Intelligence Platform

MY AirWatch is a local-first data engineering platform that ingests air-quality and weather observations, validates source health, builds analytical marts, detects pollution episodes, exposes a REST API, and provides an operational Streamlit dashboard.

The project is designed to be reproducible and honest: it preserves raw source responses, keeps missing observations visible, reports data freshness, and treats weather relationships as associations rather than causal proof.

## Product question

> How are air-quality conditions changing across selected Malaysian locations, how do weather conditions relate to those changes, and can the monitoring system explain whether its own data is trustworthy?

## Included capabilities

- Open-Meteo air-quality and weather ingestion without a normal API key
- OpenAQ-compatible source boundary documented for future station-level backfill
- Bronze raw snapshots, Silver normalized tables and Gold analytical marts
- Incremental loading with a run manifest
- Data-quality validation and sensor/source freshness monitoring
- Pollution episode detection
- Weather-association metrics
- Streamlit operational dashboard
- FastAPI REST service
- Next-day PM2.5 category model with time-aware evaluation
- Docker Compose, pytest and GitHub Actions-ready CI
- Architecture, data dictionary, runbook and design decisions

## Default locations

Kuala Lumpur, Petaling Jaya, Shah Alam, Klang, Putrajaya, Johor Bahru, George Town, Kuching and Kota Kinabalu. Edit `config/locations.yml` to change the monitored locations.

## Architecture

```text
Open-Meteo air quality + weather
        |
        v
Ingestion clients with retries, pagination and run metadata
        |
        v
Bronze: immutable JSON response snapshots
        |
        v
Silver: normalized hourly observations and source-health records
        |
        v
DuckDB analytical warehouse
        |
        v
Gold marts: latest status, daily summaries, episodes, alerts, model outputs
        |
        +--> Streamlit operational dashboard
        +--> FastAPI REST endpoints
        +--> Tableau-ready CSV exports
```

## Quick start

### 1. Configure the project

```bash
cp .env.example .env
```

The default pipeline uses Open-Meteo's public air-quality and weather endpoints. `OPENAQ_API_KEY` is reserved for an optional OpenAQ adapter; never commit a real key.

### 2. Install locally

```bash
python -m venv .venv
source .venv/bin/activate              # Windows: .venv\\Scripts\\activate
pip install -e '.[dev]'
```

### 3. Run one complete pipeline cycle

```bash
python -m src.pipeline.run_all
```

The pipeline writes DuckDB tables to `data/warehouse/my_airwatch.duckdb`, exports Gold CSVs to `data/gold/`, and writes run reports to `reports/runs/`.

### 4. Open the dashboard

```bash
streamlit run app/dashboard.py
```

### 5. Start the API

```bash
uvicorn app.api:app --reload
```

Open `http://127.0.0.1:8000/docs` for interactive API documentation.

### Docker

```bash
docker compose up --build
```

Then open:

- Dashboard: `http://localhost:8501`
- API docs: `http://localhost:8000/docs`

## Pipeline commands

```bash
python -m src.pipeline.run_all                  # ingest, validate, transform, metrics
python -m src.pipeline.run_all --days 7          # backfill recent days where supported
python -m src.pipeline.run_all --as-of 2026-10-01 # deterministic replay boundary
python -m src.pipeline.quality_report             # print latest quality summary
python -m src.models.train_pm25                   # train/evaluate next-day category model
pytest -q
```

## Data model

### Bronze

Raw JSON responses are stored under `data/bronze/<source>/ingested_date=YYYY-MM-DD/` with request metadata and SHA-256 hashes.

### Silver

- `air_quality_measurements`: timestamp, location, pollutant, value, unit, source and sensor metadata
- `weather_measurements`: timestamp, location, temperature, humidity, precipitation, wind and pressure
- `source_health`: request status, row counts, latency, freshness and error details
- `pipeline_runs`: run ID, mode, status, start/end times and record counts

### Gold

- `latest_location_status`
- `daily_location_summary`
- `pollution_episodes`
- `alerts`
- `sensor_quality_daily`
- `weather_associations`
- `pm25_model_predictions`

## Dashboard pages

### Overview

Current PM2.5/PM10 by location, severity, active alerts, latest ingestion time and coverage.

### Trends

Hourly and daily pollutant trends, rolling averages, rainfall overlays and location comparisons.

### Episodes and alerts

Detected sustained threshold events, duration, peak value, affected locations and alert state.

### Data health

Source status, freshness, coverage, rejected rows, missing readings, latest pipeline run and validation warnings.

## Model

The model is deliberately modest and explainable. It predicts the next-day PM2.5 category from recent pollution and weather features using time-ordered evaluation. It is not presented as a public-health forecast. If the dataset is too small, the pipeline records `model_status=insufficient_history` rather than fabricating performance.

## Quality rules

- No negative pollutant values
- Valid pollutant/unit combinations
- Valid latitude and longitude ranges
- Unique observation keys per source, sensor, timestamp and pollutant
- Freshness warning when a location exceeds the configured stale threshold
- Coverage percentage based on expected hourly observations
- Schema drift recorded as a run warning
- API failures recorded in the run manifest
- Unknown values remain null rather than silently becoming zero

## Limitations

OpenAQ coverage depends on available stations and source reporting. Open-Meteo provides modeled weather data, not a ground sensor at every location. Data from different sensors should not be interpreted as perfectly comparable without calibration metadata. Correlation between weather and pollution is not causal evidence. Thresholds in `config/thresholds.yml` are engineering defaults and should be reviewed against local regulatory guidance before operational use.

## Documentation

- [Architecture](docs/architecture.md)
- [Data dictionary](docs/data_dictionary.md)
- [Runbook](docs/runbook.md)
- [Design decisions](docs/decisions.md)
- [Dashboard guide](docs/dashboard.md)
- [Future work](docs/future_work.md)

## Sources

- [OpenAQ API documentation](https://docs.openaq.org/)
- [Open-Meteo API documentation](https://open-meteo.com/en/docs)
- [Malaysia official open-data API documentation](https://developer.data.gov.my/)
