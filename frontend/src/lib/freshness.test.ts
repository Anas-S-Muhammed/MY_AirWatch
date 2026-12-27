import { describe, expect, it } from "vitest";
import { ageOverview } from "./freshness";
import type { Overview } from "../types/api";

const observed = "2026-12-27T00:00:00Z";
const base = {
  state: "healthy",
  locations_reporting: 1,
  highest_pm25: 40,
  active_episodes: 1,
  locations: [{ location_id: "kl", location_name: "KL", pm25: 40, latest_observed_at: observed, status: "unhealthy" }],
} as unknown as Overview;

describe("ageOverview", () => {
  it("keeps a recent snapshot fresh", () => {
    const result = ageOverview(base, Date.parse(observed) + 2 * 3_600_000);
    expect(result.locations_reporting).toBe(1);
    expect(result.state).toBe("healthy");
  });
  it("marks an old snapshot stale", () => {
    const result = ageOverview(base, Date.parse(observed) + 48 * 3_600_000);
    expect(result.locations[0].status).toBe("stale");
    expect(result.state).toBe("stale");
    expect(result.highest_pm25).toBeNull();
    expect(result.active_episodes).toBe(0);
  });
});
