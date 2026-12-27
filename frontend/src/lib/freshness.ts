import type { DataHealth, Episode, LocationStatus, Overview } from "../types/api";

// Snapshots are frozen at export time, so age has to be re-evaluated on read.
// Without this a pipeline that stops running keeps looking "fresh" forever.
export const DEFAULT_STALE_HOURS = 6;

const ageHours = (iso: string, now: number) => Math.max(0, (now - Date.parse(iso)) / 3_600_000);

export function ageLocation(
  location: LocationStatus,
  staleHours = DEFAULT_STALE_HOURS,
  now = Date.now()
): LocationStatus {
  if (!location.latest_observed_at) return location;
  const freshness_hours = ageHours(location.latest_observed_at, now);
  return {
    ...location,
    freshness_hours,
    status: freshness_hours > staleHours ? "stale" : location.status,
  };
}

export function ageOverview(overview: Overview, now = Date.now()): Overview {
  const limit = overview.thresholds?.freshness?.stale_hours ?? DEFAULT_STALE_HOURS;
  const locations = overview.locations.map((l) => ageLocation(l, limit, now));
  const reporting = locations.filter((l) => l.latest_observed_at && l.status !== "stale");
  const values = reporting.flatMap((l) => (l.pm25 == null ? [] : [l.pm25]));
  const expired = !reporting.length && overview.locations_reporting > 0;
  return {
    ...overview,
    locations,
    locations_reporting: reporting.length,
    highest_pm25: values.length ? Math.max(...values) : null,
    active_episodes: reporting.length ? overview.active_episodes : 0,
    state: expired
      ? "stale"
      : reporting.length < overview.locations_reporting
      ? "degraded"
      : overview.state,
  };
}

export function ageEpisodes(episodes: Episode[], now = Date.now()): Episode[] {
  return episodes.map((e) =>
    e.is_active && e.ended_at && ageHours(e.ended_at, now) > DEFAULT_STALE_HOURS
      ? { ...e, is_active: false }
      : e
  );
}

export function ageHealth(health: DataHealth, now = Date.now()): DataHealth {
  const coverage = health.coverage.map((c) =>
    c.latest_observed_at && ageHours(c.latest_observed_at, now) > DEFAULT_STALE_HOURS
      ? { ...c, state: "stale" as const }
      : c
  );
  const stale_locations = coverage.filter((c) => c.state === "stale").map((c) => c.location_id);
  if (stale_locations.length <= health.stale_locations.length) return { ...health, coverage };
  return {
    ...health,
    coverage,
    stale_locations,
    state: stale_locations.length === coverage.length ? "stale" : "degraded",
    warnings: [
      ...health.warnings.filter((w) => !w.includes("freshness threshold")),
      `${stale_locations.length} configured location(s) have observations older than the freshness threshold.`,
    ],
  };
}
