CREATE TABLE IF NOT EXISTS schema_migrations (
  version INTEGER PRIMARY KEY,
  applied_at TIMESTAMPTZ NOT NULL,
  description VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_runs (
  run_id VARCHAR PRIMARY KEY,
  started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ,
  status VARCHAR,
  mode VARCHAR,
  records_fetched BIGINT DEFAULT 0,
  records_rejected BIGINT DEFAULT 0,
  warning_count BIGINT DEFAULT 0,
  error_message VARCHAR,
  duration_seconds DOUBLE
);

CREATE TABLE IF NOT EXISTS air_quality_measurements (
  observed_at TIMESTAMPTZ NOT NULL,
  location_id VARCHAR NOT NULL,
  location_name VARCHAR,
  latitude DOUBLE,
  longitude DOUBLE,
  pollutant VARCHAR NOT NULL,
  value DOUBLE,
  unit VARCHAR,
  source VARCHAR NOT NULL,
  sensor_id VARCHAR NOT NULL,
  ingested_at TIMESTAMPTZ,
  run_id VARCHAR,
  UNIQUE(observed_at, location_id, pollutant, source, sensor_id)
);

CREATE TABLE IF NOT EXISTS weather_measurements (
  observed_at TIMESTAMPTZ NOT NULL,
  location_id VARCHAR NOT NULL,
  location_name VARCHAR,
  latitude DOUBLE,
  longitude DOUBLE,
  temperature_c DOUBLE,
  humidity_pct DOUBLE,
  precipitation_mm DOUBLE,
  wind_speed_kmh DOUBLE,
  wind_direction_deg DOUBLE,
  pressure_hpa DOUBLE,
  source VARCHAR NOT NULL,
  ingested_at TIMESTAMPTZ,
  run_id VARCHAR,
  UNIQUE(observed_at, location_id, source)
);

CREATE TABLE IF NOT EXISTS source_health (
  checked_at TIMESTAMPTZ,
  source VARCHAR,
  location_id VARCHAR,
  http_status INTEGER,
  request_seconds DOUBLE,
  records_received BIGINT,
  status VARCHAR,
  error_message VARCHAR,
  run_id VARCHAR
);

CREATE TABLE IF NOT EXISTS latest_location_status AS SELECT * FROM (
  SELECT NULL::TIMESTAMPTZ AS latest_observed_at, NULL::VARCHAR AS location_id, NULL::VARCHAR AS location_name,
         NULL::DOUBLE AS co, NULL::DOUBLE AS no2, NULL::DOUBLE AS o3, NULL::DOUBLE AS pm10, NULL::DOUBLE AS pm25, NULL::DOUBLE AS so2,
         NULL::VARCHAR AS location_name_weather, NULL::DOUBLE AS latitude, NULL::DOUBLE AS longitude,
         NULL::DOUBLE AS temperature_c, NULL::DOUBLE AS humidity_pct, NULL::DOUBLE AS precipitation_mm,
         NULL::DOUBLE AS wind_speed_kmh, NULL::DOUBLE AS wind_direction_deg, NULL::DOUBLE AS pressure_hpa,
         NULL::VARCHAR AS source, NULL::TIMESTAMPTZ AS ingested_at, NULL::VARCHAR AS run_id,
         NULL::DOUBLE AS coverage_pct, NULL::VARCHAR AS status
) WHERE FALSE;

CREATE TABLE IF NOT EXISTS daily_location_summary AS SELECT * FROM (
  SELECT NULL::DATE AS day, NULL::VARCHAR AS location_id, NULL::VARCHAR AS location_name,
         NULL::DOUBLE AS pm25_mean, NULL::DOUBLE AS pm25_max, NULL::DOUBLE AS pm10_mean, NULL::DOUBLE AS precipitation_mm,
         NULL::BIGINT AS received_readings, NULL::BIGINT AS expected_readings, NULL::DOUBLE AS coverage_pct, NULL::VARCHAR AS run_id
) WHERE FALSE;

CREATE TABLE IF NOT EXISTS pollution_episodes AS SELECT * FROM (
  SELECT NULL::VARCHAR AS episode_id, NULL::VARCHAR AS location_id, NULL::VARCHAR AS location_name,
         NULL::TIMESTAMPTZ AS started_at, NULL::TIMESTAMPTZ AS ended_at,
         NULL::BIGINT AS duration_hours, NULL::BIGINT AS observation_count, NULL::BIGINT AS elapsed_hours,
         NULL::DOUBLE AS peak_pm25, NULL::VARCHAR AS severity, NULL::BOOLEAN AS is_active, NULL::VARCHAR AS run_id
) WHERE FALSE;

CREATE TABLE IF NOT EXISTS alerts AS SELECT * FROM (
  SELECT NULL::VARCHAR AS alert_id, NULL::VARCHAR AS alert_type, NULL::VARCHAR AS location_id,
         NULL::VARCHAR AS severity, NULL::TIMESTAMPTZ AS triggered_at,
         NULL::DOUBLE AS metric_value, NULL::DOUBLE AS threshold_value, NULL::VARCHAR AS message, NULL::VARCHAR AS run_id
) WHERE FALSE;

CREATE TABLE IF NOT EXISTS sensor_quality_daily AS SELECT * FROM (
  SELECT NULL::DATE AS day, NULL::VARCHAR AS location_id, NULL::VARCHAR AS location_name,
         NULL::BIGINT AS expected_readings, NULL::BIGINT AS received_readings, NULL::DOUBLE AS coverage_pct,
         NULL::TIMESTAMPTZ AS latest_observed_at, NULL::VARCHAR AS quality_status, NULL::VARCHAR AS run_id
) WHERE FALSE;

CREATE TABLE IF NOT EXISTS weather_association AS SELECT * FROM (
  SELECT NULL::VARCHAR AS metric, NULL::DOUBLE AS correlation, NULL::INTEGER AS sample_size,
         NULL::VARCHAR AS status, NULL::VARCHAR AS run_id
) WHERE FALSE;

CREATE TABLE IF NOT EXISTS model_evaluation AS SELECT * FROM (
  SELECT NULL::VARCHAR AS model_status, NULL::INTEGER AS rows, NULL::INTEGER AS training_rows, NULL::INTEGER AS evaluation_rows,
         NULL::DOUBLE AS accuracy, NULL::DOUBLE AS f1, NULL::VARCHAR AS split_day, NULL::VARCHAR AS features,
         NULL::VARCHAR AS target, NULL::VARCHAR AS evaluation, NULL::VARCHAR AS run_id
) WHERE FALSE;
