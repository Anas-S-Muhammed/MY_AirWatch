import { afterEach, describe, expect, it, vi } from "vitest";
import { getApiConfigDiagnostics, resolveApiBaseUrl } from "./api";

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

  it("fails fast with clear error in production build when no URL is configured", () => {
    vi.stubEnv("PROD", true);
    vi.stubEnv("VITE_API_BASE_URL", "");
    const res = resolveApiBaseUrl();
    expect(res.url).toBe("");
    expect(res.error).toContain("Production API URL is not configured");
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
});

