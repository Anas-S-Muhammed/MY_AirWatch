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
  observed_at TIMESTAMPTZ,
  location_id VARCHAR,
  location_name VARCHAR,
  latitude DOUBLE,
  longitude DOUBLE,
  pollutant VARCHAR,
  value DOUBLE,
  unit VARCHAR,
  source VARCHAR,
  sensor_id VARCHAR,
  ingested_at TIMESTAMPTZ,
  run_id VARCHAR,
  UNIQUE(observed_at, location_id, pollutant, source, sensor_id)
);
CREATE TABLE IF NOT EXISTS weather_measurements (
  observed_at TIMESTAMPTZ,
  location_id VARCHAR,
  location_name VARCHAR,
  latitude DOUBLE,
  longitude DOUBLE,
  temperature_c DOUBLE,
  humidity_pct DOUBLE,
  precipitation_mm DOUBLE,
  wind_speed_kmh DOUBLE,
  wind_direction_deg DOUBLE,
  pressure_hpa DOUBLE,
  source VARCHAR,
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
CREATE TABLE IF NOT EXISTS latest_location_status AS SELECT * FROM (SELECT NULL::VARCHAR AS location_id, NULL::VARCHAR AS location_name, NULL::DOUBLE AS pm25, NULL::DOUBLE AS pm10, NULL::DOUBLE AS temperature_c, NULL::DOUBLE AS precipitation_mm, NULL::DOUBLE AS coverage_pct, NULL::TIMESTAMPTZ AS latest_observed_at, NULL::VARCHAR AS status) WHERE FALSE;
CREATE TABLE IF NOT EXISTS daily_location_summary AS SELECT * FROM (SELECT NULL::DATE AS day, NULL::VARCHAR AS location_id, NULL::DOUBLE AS pm25_mean, NULL::DOUBLE AS pm25_max, NULL::DOUBLE AS pm10_mean, NULL::DOUBLE AS precipitation_mm, NULL::DOUBLE AS coverage_pct) WHERE FALSE;
CREATE TABLE IF NOT EXISTS pollution_episodes AS SELECT * FROM (SELECT NULL::VARCHAR AS episode_id, NULL::VARCHAR AS location_id, NULL::TIMESTAMPTZ AS started_at, NULL::TIMESTAMPTZ AS ended_at, NULL::BIGINT AS duration_hours, NULL::DOUBLE AS peak_pm25, NULL::VARCHAR AS severity) WHERE FALSE;
CREATE TABLE IF NOT EXISTS alerts AS SELECT * FROM (SELECT NULL::VARCHAR AS alert_id, NULL::VARCHAR AS alert_type, NULL::VARCHAR AS location_id, NULL::VARCHAR AS severity, NULL::TIMESTAMPTZ AS triggered_at, NULL::DOUBLE AS metric_value, NULL::DOUBLE AS threshold_value, NULL::VARCHAR AS message) WHERE FALSE;
CREATE TABLE IF NOT EXISTS sensor_quality_daily AS SELECT * FROM (SELECT NULL::DATE AS day, NULL::VARCHAR AS location_id, NULL::BIGINT AS expected_readings, NULL::BIGINT AS received_readings, NULL::DOUBLE AS coverage_pct, NULL::TIMESTAMPTZ AS latest_observed_at, NULL::VARCHAR AS quality_status) WHERE FALSE;
