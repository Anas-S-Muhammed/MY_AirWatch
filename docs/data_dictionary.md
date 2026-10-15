# Data dictionary

All observation timestamps are UTC. Values are nullable when the source does not provide them; absence is not represented as zero.

## Silver tables

### air_quality_measurements

One row per observed hour, configured location, pollutant and source/grid.

| Column | Meaning |
|---|---|
| observed_at | UTC source observation time |
| location_id / location_name | Configured MY AirWatch location |
| latitude / longitude | Requested grid coordinate |
| pollutant / value / unit | Normalized pollutant and reported concentration |
| source / sensor_id | Explicit provider and grid identifier |
| ingested_at / run_id | Ingestion lineage |

### weather_measurements

One row per observed or requested weather hour and location, including temperature, humidity, precipitation, wind, pressure, source, ingestion time and run ID.

### source_health

Request-level status by source, location and run: check time, HTTP status, request duration, rows received, status and safe error summary.

### pipeline_runs

One record per execution: start/end, outcome, incremental mode, records fetched/rejected, warning count, safe error summary and measured duration.

## Gold tables

All Gold tables are materialized in DuckDB and exported as CSV under `data/gold/`. Column order in the DuckDB tables matches the CSV headers.

### latest_location_status

Latest available observation per location, with pollutant readings, weather context, trailing daily coverage and configured status severity.

| Column | Type | Meaning |
|---|---|---|
| latest_observed_at | TIMESTAMPTZ | UTC time of the most recent observation for the location |
| location_id | VARCHAR | Configured MY AirWatch location ID |
| location_name | VARCHAR | Display name |
| co | DOUBLE | Carbon monoxide (µg/m³) |
| no2 | DOUBLE | Nitrogen dioxide (µg/m³) |
| o3 | DOUBLE | Ozone (µg/m³) |
| pm10 | DOUBLE | PM10 (µg/m³) |
| pm25 | DOUBLE | PM2.5 (µg/m³) |
| so2 | DOUBLE | Sulphur dioxide (µg/m³) |
| location_name_weather | VARCHAR | Location name from the weather source row |
| latitude | DOUBLE | Requested grid latitude |
| longitude | DOUBLE | Requested grid longitude |
| temperature_c | DOUBLE | 2m temperature (°C) |
| humidity_pct | DOUBLE | 2m relative humidity (%) |
| precipitation_mm | DOUBLE | Precipitation (mm) |
| wind_speed_kmh | DOUBLE | 10m wind speed (km/h) |
| wind_direction_deg | DOUBLE | 10m wind direction (degrees) |
| pressure_hpa | DOUBLE | Surface pressure (hPa) |
| source | VARCHAR | Origin provider (e.g. `open_meteo`) |
| ingested_at | TIMESTAMPTZ | UTC ingestion timestamp |
| run_id | VARCHAR | Pipeline run identifier |
| coverage_pct | DOUBLE | Mean trailing daily coverage for the location (0–100) |
| status | VARCHAR | Severity derived from latest PM2.5 (`good`, `advisory`, `unhealthy`, `severe`, `unknown`) |

### daily_location_summary

Daily aggregated values per location/day.

| Column | Type | Meaning |
|---|---|---|
| day | DATE | UTC calendar date |
| location_id | VARCHAR | Configured location ID |
| location_name | VARCHAR | Display name |
| pm25_mean | DOUBLE | Daily mean PM2.5 concentration (µg/m³) |
| pm25_max | DOUBLE | Daily maximum PM2.5 concentration (µg/m³) |
| pm10_mean | DOUBLE | Daily mean PM10 concentration (µg/m³) |
| precipitation_mm | DOUBLE | Daily total precipitation (mm) |
| received_readings | BIGINT | Distinct observed hours with readings |
| expected_readings | BIGINT | Expected hours per day (24) |
| coverage_pct | DOUBLE | `received_readings / expected_readings * 100`, capped at 100 |
| run_id | VARCHAR | Pipeline run identifier |

### pollution_episodes

Consecutive hourly PM2.5 threshold exceedances, one row per detected episode.

| Column | Type | Meaning |
|---|---|---|
| episode_id | VARCHAR | Composite key `{location_id}-{started_at ISO}` |
| location_id | VARCHAR | Configured location ID |
| location_name | VARCHAR | Display name |
| started_at | TIMESTAMPTZ | UTC start of the exceedance run |
| ended_at | TIMESTAMPTZ | UTC end of the exceedance run |
| duration_hours | BIGINT | Number of consecutive hourly observations in the episode |
| peak_pm25 | DOUBLE | Peak PM2.5 value within the episode (µg/m³) |
| severity | VARCHAR | Severity at peak (`advisory`, `unhealthy`, `severe`) |
| is_active | BOOLEAN | Whether the episode extends to the most recent observation |
| run_id | VARCHAR | Pipeline run identifier |

### sensor_quality_daily

Per-location daily coverage and quality status.

| Column | Type | Meaning |
|---|---|---|
| day | DATE | UTC calendar date |
| location_id | VARCHAR | Configured location ID |
| location_name | VARCHAR | Display name |
| expected_readings | BIGINT | Expected hours per day (24) |
| received_readings | BIGINT | Distinct observed hours with readings |
| coverage_pct | DOUBLE | Coverage percentage (0–100) |
| latest_observed_at | TIMESTAMPTZ | Latest observation timestamp for the location |
| quality_status | VARCHAR | `healthy` if coverage ≥ 75, otherwise `degraded` |
| run_id | VARCHAR | Pipeline run identifier |

### alerts

Materialized latest PM2.5 threshold exceedances from `latest_location_status`.

| Column | Type | Meaning |
|---|---|---|
| alert_id | VARCHAR | Composite key `{location_id}-{triggered_at ISO}` |
| alert_type | VARCHAR | Always `threshold_exceedance` |
| location_id | VARCHAR | Configured location ID |
| severity | VARCHAR | Severity at the exceeded value |
| triggered_at | TIMESTAMPTZ | UTC time of the triggering observation |
| metric_value | DOUBLE | Observed PM2.5 value (µg/m³) |
| threshold_value | DOUBLE | Configured unhealthy PM2.5 threshold |
| message | VARCHAR | Human-readable alert message |
| run_id | VARCHAR | Pipeline run identifier |

These are data events, not public-health warnings.

### weather_association

Spearman correlation coefficients between PM2.5 and weather metrics.

| Column | Type | Meaning |
|---|---|---|
| metric | VARCHAR | Association label (e.g. `pm25_vs_temperature_c`) |
| correlation | DOUBLE | Spearman coefficient, or null when insufficient variation |
| sample_size | INTEGER | Number of paired observations |
| status | VARCHAR | `descriptive_association` or `insufficient_history` |
| run_id | VARCHAR | Pipeline run identifier |

Correlation is descriptive, not causal.

### model_evaluation

Next-day PM2.5 category classifier results from a date-ordered holdout.

| Column | Type | Meaning |
|---|---|---|
| model_status | VARCHAR | `insufficient_history` or `evaluated` |
| rows | INTEGER | Number of consecutive-day observation pairs |
| training_rows | Integer | Rows used for training |
| evaluation_rows | Integer | Rows used for testing |
| accuracy | DOUBLE | Accuracy on the holdout, or null |
| f1 | DOUBLE | F1 score on the holdout, or null |
| split_day | VARCHAR | ISO date of the chronological split |
| features | VARCHAR | Comma-separated feature column names |
| target | VARCHAR | Target label (`next_day_unhealthy_pm25`) |
| evaluation | VARCHAR | Evaluation method description |
| run_id | VARCHAR | Pipeline run identifier |

Bronze JSON envelopes retain the complete successful API payload with source, location, request parameters, request time, ingestion time and run ID. Bronze paths partition by source, ingestion date and run.
