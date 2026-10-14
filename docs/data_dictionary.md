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

- `latest_location_status`: most recent available pollutant values, model/weather context, trailing daily coverage and configured severity.
- `daily_location_summary`: PM2.5/PM10 daily mean/max, precipitation, observation count and coverage against 24 expected hourly records.
- `pollution_episodes`: consecutive threshold observations with start/end, observation-count duration, peak, severity and active flag.
- `sensor_quality_daily`: received/expected hours, coverage percentage and quality status by location/day.
- `alerts`: materialized latest PM2.5 threshold exceedances; these are data events, not public-health warnings.
- `weather_association`: Spearman coefficients and pair counts where sample variation is sufficient. Correlation is descriptive, not causal.
- model_evaluation: next-day PM2.5 category results from a date-ordered holdout, or an explicit insufficient_history status.

Bronze JSON envelopes retain the complete successful API payload with source, location, request parameters, request time, ingestion time and run ID. Bronze paths partition by source, ingestion date and run.
