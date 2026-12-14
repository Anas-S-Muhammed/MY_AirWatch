import { afterEach, describe, expect, it, vi } from "vitest";
import { api, getApiConfigDiagnostics, resolveApiBaseUrl, resolveDataMode } from "./api";

describe("API Origin Resolution", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    delete window.__AIRWATCH_CONFIG__;
  });

  it("defaults to localhost in development when no env var is set", () => {
    vi.stubEnv("PROD", false);
    vi.stubEnv("VITE_API_BASE_URL", "");
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("http://localhost:8000");
    expect(res.error).toBeUndefined();
  });

  it("falls back to published snapshots in production when no API URL is configured", () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "");
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("");
    expect(res.error).toBeUndefined();
    const mode = resolveDataMode();
    expect(mode.kind).toBe("snapshot");
    if (mode.kind === "snapshot") {
      expect(mode.baseUrl).toContain("data/snapshots");
    }
    const diag = getApiConfigDiagnostics();
    expect(diag.hasError).toBe(false);
    expect(diag.mode).toBe("snapshot");
  });

  it("rejects localhost fallback in production builds", () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "http://localhost:8000");
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("");
    expect(res.error).toContain("Production frontend build cannot fall back to localhost");
  });

  it("accepts valid HTTPS production API URL", () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "https://api.my-airwatch.example.com/");
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("https://api.my-airwatch.example.com");
    expect(res.error).toBeUndefined();
  });

  it("supports runtime window config override", () => {
    vi.stubEnv("PROD", true);
    window.__AIRWATCH_CONFIG__ = {
      apiBaseUrl: "https://staging-api.my-airwatch.example.com",
    };
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("https://staging-api.my-airwatch.example.com");
  });

  it("rejects URLs containing credentials", () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "https://admin:pass@api.my-airwatch.example.com");
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("");
    expect(res.error).toContain("API base URL must not contain credentials");
  });

  it("provides safe diagnostics without secret leakage", () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "https://api.my-airwatch.example.com");
    const diag = getApiConfigDiagnostics();
    expect(diag.hasError).toBe(false);
    expect(diag.resolvedUrl).toBe("https://api.my-airwatch.example.com");
  });

  it("snapshot mode serves history windows anchored to the newest published observation", async () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "");
    const rows = [
      { observed_at: "2026-01-01T00:00:00Z", location_id: "kl", location_name: "Kuala Lumpur", pollutant: "pm25", value: 10, unit: "ug/m3", source: "test" },
      { observed_at: "2026-01-09T00:00:00Z", location_id: "kl", location_name: "Kuala Lumpur", pollutant: "pm25", value: 20, unit: "ug/m3", source: "test" },
    ];
    const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
      void input;
      return new Response(JSON.stringify(rows), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const result = await api.history("kl", 7);
    expect(String(fetchMock.mock.calls[0][0])).toContain("data/snapshots/history-kl.json");
    expect(result.map((r) => r.value)).toEqual([20]);
  });

  it("snapshot mode filters weather-latest to the requested location", async () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "");
    const rows = [
      { location_id: "kl", location_name: "Kuala Lumpur", observed_at: "2026-01-09T00:00:00Z", temperature_c: 30, humidity_pct: 70, precipitation_mm: 0, wind_speed_kmh: 10 },
      { location_id: "jb", location_name: "Johor Bahru", observed_at: "2026-01-09T00:00:00Z", temperature_c: 29, humidity_pct: 75, precipitation_mm: 1, wind_speed_kmh: 8 },
    ];
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(rows), { status: 200 })));
    const result = await api.weather("jb");
    expect(result).toHaveLength(1);
    expect(result[0].location_id).toBe("jb");
  });
});

