import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "./App";

const overview = {
  generated_at: "2026-10-14T00:00:00Z",
  state: "degraded",
  locations_monitored: 2,
  locations_reporting: 1,
  highest_pm25: 18.4,
  active_episodes: 0,
  sources_healthy: 1,
  sources_total: 2,
  last_successful_run: null,
  locations: [
    {
      location_id: "kl",
      location_name: "Kuala Lumpur",
      latitude: 3.14,
      longitude: 101.68,
      pm25: 18.4,
      pm10: null,
      temperature_c: 30,
      precipitation_mm: 0,
      coverage_pct: 83,
      latest_observed_at: "2026-10-14T00:00:00Z",
      freshness_hours: 1,
      status: "advisory",
    },
    {
      location_id: "jb",
      location_name: "Johor Bahru",
      latitude: 1.49,
      longitude: 103.74,
      pm25: null,
      pm10: null,
      temperature_c: null,
      precipitation_mm: null,
      coverage_pct: null,
      latest_observed_at: null,
      freshness_hours: null,
      status: "unknown",
    },
  ],
};

const health = {
  state: "degraded",
  evaluated_at: "2026-10-14T00:00:00Z",
  latest_successful_run: null,
  latest_run: null,
  sources: [],
  stale_locations: [],
  coverage: [
    {
      location_id: "kl",
      location_name: "Kuala Lumpur",
      coverage_pct: 83,
      latest_observed_at: "2026-10-14T00:00:00Z",
      state: "healthy",
    },
  ],
  warnings: ["A source check failed."],
  pipeline_runs: [],
};

const episodeRows = [
  {
    episode_id: "kl-1",
    location_id: "kl",
    location_name: "Kuala Lumpur",
    started_at: "2026-10-13T00:00:00Z",
    ended_at: "2026-10-13T02:00:00Z",
    duration_hours: 3,
    observation_count: 3,
    elapsed_hours: 2,
    peak_pm25: 42,
    severity: "unhealthy",
    is_active: false,
  },
  {
    episode_id: "jb-1",
    location_id: "jb",
    location_name: "Johor Bahru",
    started_at: "2026-10-13T00:00:00Z",
    ended_at: "2026-10-13T02:00:00Z",
    duration_hours: 3,
    observation_count: 3,
    elapsed_hours: 2,
    peak_pm25: 60,
    severity: "severe",
    is_active: true,
  },
];

function mockApi(episodes: typeof episodeRows = []) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes("/overview")
      ? overview
      : url.includes("/data-health")
      ? health
      : url.includes("/episodes")
      ? episodes
      : url.includes("/history")
      ? []
      : url.includes("/weather")
      ? []
      : [];
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState({}, "", "/");
});

describe("AirWatch dashboard", () => {
  it("renders API-backed monitoring KPIs and configured severity", async () => {
    mockApi();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Overview" }));
    expect(await screen.findByText("Air quality overview")).toBeInTheDocument();
    expect(screen.getByText("Kuala Lumpur")).toBeInTheDocument();
    expect(screen.getAllByText("18.4").length).toBeGreaterThan(0);
    expect(screen.getByText("advisory").className).toContain("badge advisory");
  });

  it("shows a real loading state while API requests are pending", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        async (input: RequestInfo | URL) => {
          const url = String(input);
          const body = url.includes("/overview") ? overview : [];
          return new Promise<Response>((resolve) =>
            setTimeout(() => resolve(new Response(JSON.stringify(body), { status: 200 })), 80)
          );
        }
      )
    );
    render(<App />);
    expect(await screen.findByText("Syncing")).toBeInTheDocument();
    expect(await screen.findByRole("heading", { name: /Air quality across/ })).toBeInTheDocument();
  });

  it("shows a recoverable API error instead of a blank dashboard", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ detail: "Connection refused" }), { status: 503 }))
    );
    render(<App />);
    expect(await screen.findByText("AirWatch data is unavailable")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
  });

  it("shows the explicit no-episode empty state", async () => {
    mockApi();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Episodes/ }));
    expect(await screen.findByText("No episodes detected")).toBeInTheDocument();
  });

  it("passes selected location and time range to the trends API", async () => {
    const fetchMock = mockApi();
    render(<App />);
    await screen.findByRole("heading", { name: /Air quality across/ });
    fireEvent.click(screen.getByRole("button", { name: "Trends" }));
    fireEvent.change(screen.getByLabelText("LOCATION"), { target: { value: "jb" } });
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([url]) =>
          String(url).includes("air-quality/history?location_id=jb&days=30")
        )
      ).toBe(true)
    );
  });

  it("maps each view to a shareable URL", async () => {
    mockApi();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "National map" }));
    expect(window.location.pathname).toBe("/map");
    fireEvent.click(screen.getByRole("button", { name: "Trends" }));
    expect(window.location.pathname).toBe("/analytics");
  });

  it("filters episodes by location and severity", async () => {
    mockApi(episodeRows);
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Episodes/ }));
    expect(await screen.findByText(/2 shown \/ 2 recorded/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("LOCATION"), { target: { value: "kl" } });
    fireEvent.change(screen.getByLabelText("SEVERITY"), { target: { value: "unhealthy" } });
    expect(await screen.findByText(/1 shown \/ 2 recorded/)).toBeInTheDocument();
    expect(screen.getAllByText("Kuala Lumpur").length).toBeGreaterThan(0);
  });

  it("renders coverage and validation warnings on data health", async () => {
    mockApi();
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: /Data health/ }));
    expect(await screen.findByText("A source check failed.")).toBeInTheDocument();
    expect(screen.getByText(/83/)).toBeInTheDocument();
  });

  it("preserves overview and renders partial warning when ancillary requests fail", async () => {
    // Overview succeeds, but health, episodes, and modelEvaluation return 500
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/overview")) {
          return new Response(JSON.stringify(overview), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: "Service degraded" }), { status: 500 });
      })
    );
    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Overview" }));
    // Overview data must STILL render successfully!
    expect(await screen.findByText("Air quality overview")).toBeInTheDocument();
    expect(screen.getByText("Kuala Lumpur")).toBeInTheDocument();
    // Partial notice must be visible
    expect(await screen.findByText(/Partial data notice/)).toBeInTheDocument();
  });

  it("neutralizes formula injection in CSV export while preserving numeric values", async () => {
    const historySample = [
      {
        observed_at: "2026-10-14T00:00:00Z",
        location_id: "=cmd|' /C calc'!A0",
        location_name: "@MaliciousLocation",
        pollutant: "+pm25",
        value: 12.5,
        unit: "-ug/m3",
        source: "=HYPERLINK(\"http://evil.com\")",
      },
    ];

    let capturedBlob: Blob | null = null;
    const createObjectURLMock = vi.fn((blob: Blob) => {
      capturedBlob = blob;
      return "blob:fake-url";
    });
    const urlStatics = URL as unknown as {
      createObjectURL?: unknown;
      revokeObjectURL?: unknown;
    };
    const prevCreate = urlStatics.createObjectURL;
    const prevRevoke = urlStatics.revokeObjectURL;
    urlStatics.createObjectURL = createObjectURLMock;
    urlStatics.revokeObjectURL = vi.fn();

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes("/history")) {
          return new Response(JSON.stringify(historySample), { status: 200 });
        }
        if (url.includes("/overview")) {
          return new Response(JSON.stringify(overview), { status: 200 });
        }
        if (url.includes("/data-health")) {
          return new Response(JSON.stringify(health), { status: 200 });
        }
        return new Response(JSON.stringify([]), { status: 200 });
      })
    );

    render(<App />);
    fireEvent.click(screen.getByRole("button", { name: "Trends" }));

    const downloadBtn = await screen.findByRole("button", { name: "Download CSV" });
    await waitFor(() => expect(downloadBtn).not.toBeDisabled());
    fireEvent.click(downloadBtn);

    expect(createObjectURLMock).toHaveBeenCalled();
    expect(capturedBlob).not.toBeNull();
    const text = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(reader.error);
      reader.readAsText(capturedBlob as unknown as Blob);
    });
    expect(text).toContain(`"'=cmd`);
    expect(text).toContain(`"'@MaliciousLocation`);
    expect(text).toContain(`"12.5"`);
    urlStatics.createObjectURL = prevCreate;
    urlStatics.revokeObjectURL = prevRevoke;
  });
});
