# Data dictionary

| Table | Key fields | Meaning |
|---|---|---|
| `air_quality_measurements` | observed_at, location_id, pollutant, source, sensor_id | Normalized pollutant observations |
| `weather_measurements` | observed_at, location_id, source | Hourly modeled weather variables |
| `source_health` | checked_at, source, location_id, run_id | Request status and freshness evidence |
| `pipeline_runs` | run_id | Pipeline execution metadata |
| `daily_location_summary` | day, location_id | Daily pollutant and coverage metrics |
| `latest_location_status` | location_id | Latest operational status per location |
| `pollution_episodes` | episode_id | Sustained threshold exceedances |
| `alerts` | alert_id | Operational alert records |
| `sensor_quality_daily` | day, location_id | Expected versus received observations |

All timestamps are UTC in storage. Display layers may convert them to Asia/Kuala_Lumpur. A blank value means unavailable; it is not the same as a measured zero.
