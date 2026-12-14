export type PlatformState = "healthy" | "degraded" | "stale" | "failed" | "unknown";

export interface LocationStatus {
  location_id: string;
  location_name: string;
  latitude?: number | null;
  longitude?: number | null;
  pm25?: number | null;
  pm10?: number | null;
  temperature_c?: number | null;
  precipitation_mm?: number | null;
  coverage_pct?: number | null;
  latest_observed_at?: string | null;
  freshness_hours?: number | null;
  status: string;
}

export interface PipelineRun {
  run_id: string;
  started_at: string | null;
  finished_at: string | null;
  status: string | null;
  records_fetched: number;
  records_rejected: number;
  warning_count: number;
  error_message: string | null;
  duration_seconds?: number | null;
}

export interface PollutantThresholds {
  advisory: number;
  unhealthy: number;
  severe: number;
}

export interface Overview {
  generated_at: string;
  state: PlatformState;
  locations_monitored: number;
  locations_reporting: number;
  highest_pm25: number | null;
  active_episodes: number;
  sources_healthy: number;
  sources_total: number;
  last_successful_run: PipelineRun | null;
  locations: LocationStatus[];
  thresholds?: {
    pollutants?: Partial<Record<"pm25" | "pm10", PollutantThresholds>>;
    freshness?: { stale_hours?: number };
    episodes?: { minimum_hours?: number; pollutant?: string };
  };
}

export interface SourceHealth {
  source: string;
  location_id: string | null;
  checked_at: string | null;
  status: string;
  http_status: number | null;
  records_received: number;
  request_seconds: number | null;
  error_message: string | null;
}

export interface DataHealth {
  state: PlatformState;
  evaluated_at: string;
  latest_successful_run: PipelineRun | null;
  latest_run: PipelineRun | null;
  sources: SourceHealth[];
  stale_locations: string[];
  coverage: Array<{
    location_id: string;
    location_name: string;
    coverage_pct: number | null;
    latest_observed_at: string | null;
    state: PlatformState;
  }>;
  warnings: string[];
  pipeline_runs: PipelineRun[];
}

export interface HistoryPoint {
  observed_at: string;
  location_id: string;
  location_name: string;
  pollutant: string;
  value: number;
  unit: string;
  source: string;
}

export interface Episode {
  episode_id: string;
  location_id: string;
  location_name?: string | null;
  started_at: string | null;
  ended_at: string | null;
  duration_hours: number;
  observation_count?: number;
  elapsed_hours?: number;
  peak_pm25: number;
  severity: string;
  is_active: boolean;
}

export interface WeatherPoint {
  location_id: string;
  location_name: string;
  observed_at: string | null;
  temperature_c: number | null;
  humidity_pct: number | null;
  precipitation_mm: number | null;
  wind_speed_kmh: number | null;
  wind_direction_deg?: number | null;
  pressure_hpa?: number | null;
  source?: string | null;
}

export interface ModelEvaluation {
  model_status: string;
  rows: number;
  training_rows: number;
  evaluation_rows: number;
  accuracy: number | null;
  f1: number | null;
  split_day: string | null;
  features: string;
  target: string;
  evaluation: string;
  run_id: string | null;
}
