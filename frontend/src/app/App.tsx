import {
  lazy,
  Suspense,
  useCallback,
  useEffect,
  useRef,
  useMemo,
  useState,
} from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Cloud,
  Database,
  Factory,
  Home as HomeIcon,
  Map as MapIcon,
  Moon,
  RefreshCw,
  ShieldCheck,
  Sun,
  Wind,
} from "lucide-react";
import { api, ApiConfigError } from "../lib/api";
import Landing from "../components/Landing";
import MalaysiaMap from "../components/MalaysiaMap";
import ErrorBoundary from "../components/ErrorBoundary";
const TrendChart = lazy(() => import("../components/TrendChart"));
import type {
  DataHealth,
  Episode,
  HistoryPoint,
  Overview,
  ModelEvaluation,
  PlatformState,
  WeatherPoint,
} from "../types/api";

type Page = "home" | "overview" | "map" | "trends" | "episodes" | "health" | "method";

const routes: Record<Page, string> = {
  home: "/",
  overview: "/dashboard",
  map: "/map",
  trends: "/analytics",
  episodes: "/episodes",
  health: "/data-health",
  method: "/methodology",
};

const pageFromPath = (pathname: string): Page => {
  const normalized = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return (
    (Object.entries(routes).find(([, path]) => path === normalized)?.[0] as Page | undefined) ??
    "home"
  );
};

const nav: { id: Page; label: string; icon: typeof Activity }[] = [
  { id: "home", label: "Discover", icon: HomeIcon },
  { id: "overview", label: "Overview", icon: Activity },
  { id: "map", label: "National map", icon: MapIcon },
  { id: "trends", label: "Trends", icon: BarChart3 },
  { id: "episodes", label: "Episodes", icon: AlertTriangle },
  { id: "health", label: "Data health", icon: ShieldCheck },
  { id: "method", label: "Methodology", icon: BookOpen },
];

const fmt = (v: number | null | undefined, d = 1) =>
  v == null || !Number.isFinite(v) ? "—" : v.toLocaleString("en-MY", { maximumFractionDigits: d });

const time = (v: string | null | undefined) =>
  v
    ? new Intl.DateTimeFormat("en-MY", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Kuala_Lumpur",
      }).format(new Date(v))
    : "—";

const status = (s: string | null | undefined): PlatformState =>
  s === "healthy" || s === "degraded" || s === "stale" || s === "failed" ? s : "unknown";

function downloadCsv(rows: HistoryPoint[], locationId: string, days: number) {
  const columns = [
    "observed_at",
    "location_id",
    "location_name",
    "pollutant",
    "value",
    "unit",
    "source",
  ] as const;

  const sanitizeCell = (key: string, value: unknown): string => {
    const str = String(value ?? "");
    // Spreadsheet formula injection protection:
    // If an untrusted text value starts with =, +, -, or @, neutralize with a leading single quote.
    // Do NOT alter numeric measurement fields.
    if (key !== "value" && /^[=+\-@]/.test(str)) {
      return `"'${str.replaceAll('"', '""')}"`;
    }
    return `"${str.replaceAll('"', '""')}"`;
  };

  const header = columns.join(",");
  const body = rows
    .map((row) => columns.map((col) => sanitizeCell(col, row[col])).join(","))
    .join("\r\n");
  const csv = `\uFEFF${header}\r\n${body}`;

  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `my-airwatch-${encodeURIComponent(locationId)}-${days}d.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Badge({ value }: { value: string }) {
  return (
    <span className={`badge ${value.toLowerCase()}`}>
      <i />
      {value}
    </span>
  );
}

function Empty({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="empty" role="status">
      <div className="empty-mark">
        <Database size={20} />
      </div>
      <strong>{title}</strong>
      <p>{detail}</p>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="skeleton-wrap" aria-label="Loading data">
      <i className="skeleton" />
      <i className="skeleton" />
      <i className="skeleton" />
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState<Page>(pageFromPath(window.location.pathname));
  const [overview, setOverview] = useState<Overview | null>(null);
  const [health, setHealth] = useState<DataHealth | null>(null);
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [weather, setWeather] = useState<WeatherPoint[]>([]);
  const [weatherSeries, setWeatherSeries] = useState<WeatherPoint[]>([]);
  const [weatherLoading, setWeatherLoading] = useState(false);
  const [weatherError, setWeatherError] = useState("");
  const [modelEvaluation, setModelEvaluation] = useState<ModelEvaluation | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [ancillaryWarning, setAncillaryWarning] = useState<string | null>(null);
  const [location, setLocation] = useState("");
  const [days, setDays] = useState(30);
  const [episodeLocation, setEpisodeLocation] = useState("all");
  const [episodeSeverity, setEpisodeSeverity] = useState("all");
  const [refresh, setRefresh] = useState(0);
  const [theme, setTheme] = useState<"light" | "dark">("light");

  const navigate = useCallback((next: Page) => {
    setPage(next);
    const path = routes[next];
    if (window.location.pathname !== path) {
      window.history.pushState({ page: next }, "", path);
    }
  }, []);

  const toggleTheme = useCallback(() => {
    const next = theme === "light" ? "dark" : "light";
    setTheme(next);
    localStorage.setItem("airwatch:theme", next);
    document.documentElement.setAttribute("data-theme", next);
  }, [theme]);

  useEffect(() => {
    const saved = localStorage.getItem("airwatch:theme") as "light" | "dark" | null;
    const system = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    const initial = saved ?? system;
    setTheme(initial);
    document.documentElement.setAttribute("data-theme", initial);

    const onSystemChange = (event: MediaQueryListEvent) => {
      const next = event.matches ? "dark" : "light";
      if (!localStorage.getItem("airwatch:theme")) setTheme(next);
      document.documentElement.setAttribute(
        "data-theme",
        (localStorage.getItem("airwatch:theme") as "light" | "dark" | null) ?? next
      );
    };
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    media.addEventListener("change", onSystemChange);
    return () => media.removeEventListener("change", onSystemChange);
  }, []);

  useEffect(() => {
    const onPopState = () => setPage(pageFromPath(window.location.pathname));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  const hasData = useRef(false);

  // Decoupled initial load: overview is core; ancillary requests (health, episodes, model) are optional
  const load = useCallback(async (signal: AbortSignal) => {
    // Background refreshes keep the current data on screen instead of a loading state.
    if (!hasData.current) setLoading(true);
    setError("");
    setAncillaryWarning(null);

    try {
      const [overviewRes, healthRes, episodesRes, modelRes] = await Promise.allSettled([
        api.overview(signal),
        api.health(signal),
        api.episodes(signal),
        api.modelEvaluation(signal),
      ]);

      if (overviewRes.status === "fulfilled") {
        const o = overviewRes.value;
        hasData.current = true;
        setOverview(o);
        setLocation((old) => old || o.locations[0]?.location_id || "");
      } else if (!signal.aborted) {
        const err = overviewRes.reason;
        setError(
          err instanceof ApiConfigError
            ? err.message
            : err instanceof Error
            ? err.message
            : "Could not reach AirWatch API"
        );
      }

      const warnings: string[] = [];

      if (healthRes.status === "fulfilled") {
        setHealth(healthRes.value);
      } else if (!signal.aborted) {
        warnings.push("Data health status is currently unavailable.");
      }

      if (episodesRes.status === "fulfilled" && Array.isArray(episodesRes.value)) {
        setEpisodes(episodesRes.value);
      } else if (!signal.aborted) {
        warnings.push("Episode history could not be refreshed.");
      }

      if (modelRes.status === "fulfilled") {
        setModelEvaluation(modelRes.value[0] ?? null);
      } else if (!signal.aborted) {
        warnings.push("Model evaluation metrics could not be loaded.");
      }

      if (warnings.length > 0 && overviewRes.status === "fulfilled") {
        setAncillaryWarning(warnings.join(" "));
      }
    } finally {
      if (!signal.aborted) setLoading(false);
    }
  }, []);

  useEffect(() => {
    const c = new AbortController();
    void load(c.signal);
    return () => c.abort();
  }, [load, refresh]);

  // Keep an open tab current: reload every 10 minutes and when the tab is shown again.
  useEffect(() => {
    const reload = () => {
      if (document.visibilityState === "visible") setRefresh((x) => x + 1);
    };
    const timer = window.setInterval(reload, 10 * 60 * 1000);
    document.addEventListener("visibilitychange", reload);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", reload);
    };
  }, []);

  // Independent fetch for history and weather with cancellation and distinct errors
  useEffect(() => {
    if (page !== "trends" || !location) return;
    const c = new AbortController();

    setHistoryLoading(true);
    setHistoryError("");
    api
      .history(location, days, c.signal)
      .then((data) => {
        if (!c.signal.aborted) {
          setHistory(data);
          setHistoryLoading(false);
        }
      })
      .catch((err) => {
        if (!c.signal.aborted) {
          setHistory([]);
          setHistoryLoading(false);
          setHistoryError(err instanceof Error ? err.message : "Failed to load trend history");
        }
      });

    setWeatherLoading(true);
    setWeatherError("");
    api
      .weather(location, c.signal)
      .then((rows) => {
        if (!c.signal.aborted) {
          setWeather(rows);
          setWeatherLoading(false);
        }
      })
      .catch((err) => {
        if (!c.signal.aborted) {
          setWeather([]);
          setWeatherLoading(false);
          setWeatherError(err instanceof Error ? err.message : "Weather context unavailable");
        }
      });

    // Chart-only series: if it is missing, the pollutant lines still draw.
    setWeatherSeries([]);
    api
      .weatherHistory(location, days, c.signal)
      .then((rows) => {
        if (!c.signal.aborted && Array.isArray(rows)) setWeatherSeries(rows);
      })
      .catch(() => undefined);

    return () => c.abort();
  }, [page, location, days, refresh]);

  const chart = useMemo(() => {
    const m = new Map<
      string,
      {
        time: string;
        PM2_5?: number;
        PM10?: number;
        temperature_c?: number;
        humidity_pct?: number;
        precipitation_mm?: number;
      }
    >();

    for (const p of history) {
      const k = new Date(p.observed_at).toLocaleString("en-MY", {
        timeZone: "Asia/Kuala_Lumpur",
        day: "2-digit",
        month: "short",
        hour: "2-digit",
      });
      const row = m.get(k) ?? { time: k };
      if (p.pollutant === "pm25") row.PM2_5 = p.value;
      if (p.pollutant === "pm10") row.PM10 = p.value;
      m.set(k, row);
    }

    for (const w of weatherSeries) {
      const k = new Date(w.observed_at ?? "").toLocaleString("en-MY", {
        timeZone: "Asia/Kuala_Lumpur",
        day: "2-digit",
        month: "short",
        hour: "2-digit",
      });
      const row = m.get(k);
      if (!row) continue;
      row.temperature_c = w.temperature_c ?? undefined;
      row.humidity_pct = w.humidity_pct ?? undefined;
      row.precipitation_mm = w.precipitation_mm ?? undefined;
      m.set(k, row);
    }

    return [...m.values()];
  }, [history, weatherSeries]);

  const state = status(overview?.state ?? health?.state);
  const visibleEpisodes = (Array.isArray(episodes) ? episodes : []).filter(
    (e) =>
      (episodeLocation === "all" || e.location_id === episodeLocation) &&
      (episodeSeverity === "all" ||
        (episodeSeverity === "active" ? e.is_active : e.severity === episodeSeverity))
  );

  useEffect(() => {
    const openTrends = (event: Event) => {
      const detail = (event as CustomEvent<string>).detail;
      if (detail) {
        setLocation(detail);
        navigate("trends");
      }
    };
    window.addEventListener("airwatch:open-trends", openTrends);
    return () => window.removeEventListener("airwatch:open-trends", openTrends);
  }, [navigate]);

  return (
    <div className="shell" data-theme={theme}>
      <aside className="sidebar">
        <a
          className="brand"
          href="/"
          onClick={(e) => {
            e.preventDefault();
            navigate("home");
          }}
        >
          <span className="brand-icon">
            <Wind size={20} />
          </span>
          <span>
            MY <b>AirWatch</b>
            <small>ENVIRONMENTAL INTELLIGENCE</small>
          </span>
        </a>
        <div className="side-label">MONITOR</div>
        <nav aria-label="Primary navigation">
          {nav.map((n) => (
            <button
              key={n.id}
              className={page === n.id ? "nav-item active" : "nav-item"}
              aria-label={n.label}
              aria-current={page === n.id ? "page" : undefined}
              onClick={() => navigate(n.id)}
            >
              <n.icon size={17} />
              {n.label}
              {n.id === "health" && health?.state !== "healthy" && <span className="nav-ping" />}
            </button>
          ))}
        </nav>
        <div className="side-bottom">
          <div className="source-mini">
            <span className="source-icon">
              <Cloud size={16} />
            </span>
            <div>
              <small>PRIMARY SOURCE</small>
              <b>Open-Meteo</b>
            </div>
            <i className="live-dot" />
          </div>
          <p>Public atmospheric model data. Grid estimates are not station readings.</p>
          <span className="version">AIRWATCH / LOCAL MONITOR</span>
        </div>
      </aside>

      <main className="main" id="main-content">
        <header className="topbar">
          <div className="breadcrumb">
            MALAYSIA <span>/</span> {nav.find((n) => n.id === page)?.label.toUpperCase()}
          </div>
          <div className="top-actions" aria-live="polite">
            <span className="updated">
              <i className={state} />
              {loading ? "Syncing" : state === "unknown" ? "No data" : state}
            </span>
            <button
              className="icon-button"
              aria-label="Refresh data"
              onClick={() => setRefresh((x) => x + 1)}
            >
              <RefreshCw size={16} />
            </button>
            <button className="theme-toggle" aria-label="Toggle theme" onClick={toggleTheme}>
              {theme === "light" ? <Moon size={16} /> : <Sun size={16} />}
            </button>
          </div>
        </header>

        <div className="page-content">
          {page === "home" && (
            <Landing
              overview={overview}
              loading={loading}
              error={error}
              onRetry={() => setRefresh((x) => x + 1)}
              onNavigate={navigate}
            />
          )}

          {page === "map" && (
            <ErrorBoundary fallbackTitle="The national map could not be displayed.">
              <MalaysiaMap
                locations={overview?.locations ?? []}
                thresholds={overview?.thresholds?.pollutants}
              />
            </ErrorBoundary>
          )}

          {page === "overview" && (
            <>
              <div className="page-head">
                <div>
                  <div className="eyebrow">NATIONAL AIR QUALITY MONITOR</div>
                  <h1>Air quality overview</h1>
                  <p>Latest PM2.5 and PM10 estimates for monitored locations across Malaysia.</p>
                </div>
                <div className="asof">
                  <span>LAST PIPELINE RUN</span>
                  <b>
                    {overview?.last_successful_run
                      ? time(overview.last_successful_run.finished_at)
                      : "Waiting for first run"}
                  </b>
                </div>
              </div>

              {error && (
                <div className="alert-panel" role="alert">
                  <AlertTriangle size={18} />
                  <div>
                    <b>AirWatch API is unavailable</b>
                    <p>{error}. Check that the API is running, then retry.</p>
                  </div>
                  <button onClick={() => setRefresh((x) => x + 1)}>Retry</button>
                </div>
              )}

              {ancillaryWarning && (
                <div className="alert-panel partial-warning" role="status">
                  <AlertTriangle size={16} />
                  <div>
                    <b>Partial data notice</b>
                    <p>{ancillaryWarning}</p>
                  </div>
                </div>
              )}

              {loading && !overview ? (
                <Skeleton />
              ) : (
                overview && (
                  <>
                    <div className="state-banner">
                      <span className="state-symbol">
                        <Activity size={17} />
                      </span>
                      <div>
                        <b>
                          {state === "healthy"
                            ? "Monitoring systems operational"
                            : state === "unknown"
                            ? "Waiting for source observations"
                            : `Platform ${state}`}
                        </b>
                        <span>
                          {overview.locations_reporting} of {overview.locations_monitored} configured
                          locations reporting · {health?.latest_run?.warning_count ?? 0} quality
                          warnings in latest run
                        </span>
                      </div>
                      <button onClick={() => navigate("health")}>
                        View data health <ArrowUpRight size={15} />
                      </button>
                    </div>

                    <div className="kpis">
                      {[
                        [
                          "LOCATIONS REPORTING",
                          overview.locations_reporting,
                          `/ ${overview.locations_monitored}`,
                          "Available source observations",
                        ],
                        [
                          "HIGHEST PM2.5",
                          fmt(overview.highest_pm25),
                          "µg/m³",
                          "Latest available reading",
                        ],
                        [
                          "DETECTED EPISODES",
                          overview.active_episodes,
                          "active",
                          "Threshold exceedances in history",
                        ],
                        [
                          "SOURCE STATUS",
                          overview.sources_healthy,
                          `/ ${overview.sources_total}`,
                          "Healthy source checks",
                        ],
                      ].map(([label, value, unit, foot], i) => (
                        <article className="kpi" key={label as string}>
                          <div className="kpi-label">
                            {label}
                            <span>
                              {i === 2 ? (
                                <AlertTriangle size={15} />
                              ) : i === 1 ? (
                                <Activity size={15} />
                              ) : i === 3 ? (
                                <Database size={15} />
                              ) : (
                                <Wind size={15} />
                              )}
                            </span>
                          </div>
                          <div className="kpi-value">
                            {value}
                            <small> {unit}</small>
                          </div>
                          <div className="kpi-foot">{foot}</div>
                        </article>
                      ))}
                    </div>

                    <div className="kpis">
                      {(() => {
                        const current = overview.locations.filter(
                          (l) => l.status !== "stale" && l.pm25 != null
                        );
                        const values = current.map((l) => l.pm25 as number);
                        const advisory = overview.thresholds?.pollutants?.pm25?.advisory ?? 15;
                        const average = values.length
                          ? values.reduce((a, b) => a + b, 0) / values.length
                          : null;
                        const items: Array<[string, string | number, string, string]> = [
                          ["AVERAGE PM2.5", fmt(average), "µg/m³", `Across ${values.length} current locations`],
                          ["LOWEST PM2.5", fmt(values.length ? Math.min(...values) : null), "µg/m³", "Latest available reading"],
                          [
                            "ABOVE ADVISORY",
                            values.length ? values.filter((v) => v >= advisory).length : "—",
                            `/ ${values.length}`,
                            `Locations at or above ${advisory} µg/m³`,
                          ],
                          [
                            "RECORDS FETCHED",
                            health?.latest_run?.records_fetched?.toLocaleString("en-MY") ?? "—",
                            "",
                            "In the latest pipeline run",
                          ],
                        ];
                        return items.map(([label, value, unit, foot]) => (
                          <article className="kpi" key={label}>
                            <div className="kpi-label">{label}</div>
                            <div className="kpi-value">
                              {value}
                              <small> {unit}</small>
                            </div>
                            <div className="kpi-foot">{foot}</div>
                          </article>
                        ));
                      })()}
                    </div>

                    <div className="section-heading">
                      <div>
                        <span className="eyebrow">LOCATION INTELLIGENCE</span>
                        <h2>Latest by location</h2>
                      </div>
                      <span className="unit-note">Concentration · µg/m³</span>
                    </div>

                    {overview.locations.length === 0 ? (
                      <Empty
                        title="No location observations yet"
                        detail="Run the ingestion pipeline to populate the warehouse. Source gaps remain visible; values are never fabricated."
                      />
                    ) : (
                      <div className="table-card">
                        <div className="table-scroll">
                          <table>
                            <thead>
                              <tr>
                                <th>LOCATION</th>
                                <th>PM2.5</th>
                                <th>PM10</th>
                                <th>24H COVERAGE</th>
                                <th>OBSERVED AT · MYT</th>
                                <th>STATUS</th>
                              </tr>
                            </thead>
                            <tbody>
                              {overview.locations.map((l) => (
                                <tr key={l.location_id}>
                                  <td>
                                    <div className="loc-name">
                                      <span className="loc-dot" />
                                      <b>{l.location_name}</b>
                                      <small>
                                        {l.latitude?.toFixed(3)}, {l.longitude?.toFixed(3)}
                                      </small>
                                    </div>
                                  </td>
                                  <td className="num">{fmt(l.pm25)}</td>
                                  <td className="num muted">{fmt(l.pm10)}</td>
                                  <td>
                                    <div className="coverage">
                                      <span>{fmt(l.coverage_pct, 0)}%</span>
                                      <div>
                                        <i
                                          style={{
                                            width: `${Math.max(
                                              0,
                                              Math.min(100, l.coverage_pct ?? 0)
                                            )}%`,
                                          }}
                                        />
                                      </div>
                                    </div>
                                  </td>
                                  <td className="observed">{time(l.latest_observed_at)}</td>
                                  <td>
                                    <Badge value={l.status} />
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                        <div className="table-foot">
                          <span>Showing {overview.locations.length} configured locations</span>
                          <span>Source: Open-Meteo air-quality model · nearby places can share a grid cell</span>
                        </div>
                      </div>
                    )}

                    <div className="below-grid">
                      <article className="panel">
                        <div className="panel-title">
                          <div>
                            <span className="eyebrow">THRESHOLD WATCH</span>
                            <h3>Detected episodes</h3>
                          </div>
                          <button className="text-link" onClick={() => navigate("episodes")}>
                            View history <ArrowUpRight size={14} />
                          </button>
                        </div>
                        {episodes.length ? (
                          episodes.slice(0, 3).map((e) => (
                            <div className="episode-row" key={e.episode_id}>
                              <span className="episode-mark">
                                <AlertTriangle size={15} />
                              </span>
                              <div>
                                <b>{e.location_name ?? e.location_id}</b>
                                <small>
                                  {time(e.started_at)} · {e.duration_hours}h observed above
                                  threshold
                                </small>
                              </div>
                              <strong>
                                {fmt(e.peak_pm25)}
                                <small>µg/m³ peak</small>
                              </strong>
                            </div>
                          ))
                        ) : (
                          <div className="quiet-row">
                            <CheckCircle2 size={17} /> No detected threshold episodes in available
                            history.
                          </div>
                        )}
                      </article>

                      <article className="panel trust-panel">
                        <div className="panel-title">
                          <div>
                            <span className="eyebrow">DATA CONFIDENCE</span>
                            <h3>Trust the reading</h3>
                          </div>
                          <ShieldCheck size={18} />
                        </div>
                        <p>
                          Each value has an observation time and source status. Low coverage and
                          stale data remain visible.
                        </p>
                        <button className="button-secondary" onClick={() => navigate("health")}>
                          Inspect source health <ArrowUpRight size={14} />
                        </button>
                      </article>
                    </div>
                  </>
                )
              )}
            </>
          )}

          {page === "trends" && (
            <>
              <div className="page-head">
                <div>
                  <div className="eyebrow">TIME SERIES EXPLORER</div>
                  <h1>Patterns over time.</h1>
                  <p>Observed pollutant readings shown in Malaysia Time.</p>
                </div>
                <div className="filters">
                  <label>
                    LOCATION
                    <select value={location} onChange={(e) => setLocation(e.target.value)}>
                      {overview?.locations.map((l) => (
                        <option key={l.location_id} value={l.location_id}>
                          {l.location_name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    WINDOW
                    <select value={days} onChange={(e) => setDays(Number(e.target.value))}>
                      <option value={7}>7 days</option>
                      <option value={30}>30 days</option>
                      <option value={90}>90 days</option>
                    </select>
                  </label>
                </div>
              </div>

              {historyError && (
                <div className="alert-panel" role="alert">
                  <AlertTriangle size={16} />
                  <span>{historyError}</span>
                  <button onClick={() => setRefresh((x) => x + 1)}>Retry</button>
                </div>
              )}

              <article className="panel chart-panel">
                <div className="panel-title">
                  <div>
                    <span className="eyebrow">AVAILABLE SOURCE OBSERVATIONS</span>
                    <h3>PM2.5 and PM10</h3>
                  </div>
                  <div className="legend">
                    <i /> PM2.5 <i className="legend-two" /> PM10 <i className="legend-three" />{" "}
                    Weather
                  </div>
                </div>
                <div className="chart-meta">
                  µg/m³ <span>· Hours represented in Asia/Kuala_Lumpur</span>
                </div>
                {historyLoading ? (
                  <Skeleton />
                ) : chart.length ? (
                  <ErrorBoundary fallbackTitle="The trend chart could not be displayed.">
                    <Suspense fallback={<Skeleton />}>
                      <TrendChart data={chart} weather={weatherSeries} />
                    </Suspense>
                  </ErrorBoundary>
                ) : (
                  <Empty
                    title="No readings in this window"
                    detail="Try another location or rerun the pipeline. Missing hours are not interpolated."
                  />
                )}
              </article>

              <div className="weather-summary">
                <div className="weather-title">
                  <span className="eyebrow">MODELED WEATHER CONTEXT</span>
                  <small>
                    {weatherLoading
                      ? "Loading weather context..."
                      : weatherError
                      ? weatherError
                      : weather.length
                      ? "Observed at " + time(weather[0].observed_at)
                      : "Weather observation unavailable"}
                  </small>
                </div>
                <div className="weather-metrics">
                  {weather.length
                    ? [
                        [
                          "TEMPERATURE",
                          weather[0].temperature_c == null
                            ? "—"
                            : fmt(weather[0].temperature_c) + " °C",
                        ],
                        [
                          "HUMIDITY",
                          weather[0].humidity_pct == null
                            ? "—"
                            : fmt(weather[0].humidity_pct, 0) + "%",
                        ],
                        [
                          "RAINFALL",
                          weather[0].precipitation_mm == null
                            ? "—"
                            : fmt(weather[0].precipitation_mm) + " mm",
                        ],
                        [
                          "WIND",
                          weather[0].wind_speed_kmh == null
                            ? "—"
                            : fmt(weather[0].wind_speed_kmh) + " km/h",
                        ],
                      ].map(([label, value]) => (
                        <article className="weather-metric" key={label as string}>
                          <small>{label}</small>
                          <b>{value}</b>
                        </article>
                      ))
                    : [
                        ["TEMPERATURE", "—"],
                        ["HUMIDITY", "—"],
                        ["RAINFALL", "—"],
                        ["WIND", "—"],
                      ].map(([label, value]) => (
                        <article className="weather-metric" key={label as string}>
                          <small>{label}</small>
                          <b>{value}</b>
                        </article>
                      ))}
                </div>
              </div>

              <article className="panel observations-panel">
                <div className="panel-title">
                  <div>
                    <span className="eyebrow">OBSERVATIONS</span>
                    <h3>Recent available readings</h3>
                  </div>
                  <button
                    className="button-secondary"
                    disabled={!history.length}
                    onClick={() => downloadCsv(history, location, days)}
                  >
                    Download CSV
                  </button>
                </div>
                {history.length ? (
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>OBSERVED AT · MYT</th>
                          <th>POLLUTANT</th>
                          <th>VALUE</th>
                          <th>SOURCE</th>
                        </tr>
                      </thead>
                      <tbody>
                        {[...history]
                          .slice(-12)
                          .reverse()
                          .map((point, index) => (
                            <tr key={point.observed_at + point.pollutant + index}>
                              <td className="observed">{time(point.observed_at)}</td>
                              <td>{point.pollutant.toUpperCase()}</td>
                              <td className="num">
                                {fmt(point.value)} {point.unit}
                              </td>
                              <td>{point.source.replaceAll("_", " ")}</td>
                            </tr>
                          ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <Empty
                    title="No recent readings"
                    detail="The table will populate when the selected location has available observations."
                  />
                )}
              </article>

              <div className="notice">
                <Cloud size={17} />
                <p>
                  Open-Meteo provides gridded model estimates, not measurements from regulatory
                  ground stations.
                </p>
              </div>
            </>
          )}

          {page === "episodes" && (
            <>
              <div className="page-head">
                <div>
                  <div className="eyebrow">POLLUTION EPISODES</div>
                  <h1>Events, with context.</h1>
                  <p>Detected runs of hourly PM2.5 above the configured threshold.</p>
                </div>
                <span className="count-chip">
                  {visibleEpisodes.length} shown / {episodes.length} recorded
                </span>
              </div>
              <div className="filters episode-filters">
                <label>
                  LOCATION
                  <select
                    value={episodeLocation}
                    onChange={(e) => setEpisodeLocation(e.target.value)}
                  >
                    <option value="all">All locations</option>
                    {[
                      ...new Map(
                        episodes.map(
                          (item) => [item.location_id, item.location_name ?? item.location_id] as const
                        )
                      ).entries(),
                    ].map(([id, name]) => (
                      <option key={id} value={id}>
                        {name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  SEVERITY
                  <select
                    value={episodeSeverity}
                    onChange={(e) => setEpisodeSeverity(e.target.value)}
                  >
                    <option value="all">All severities</option>
                    <option value="active">Active</option>
                    <option value="severe">Severe</option>
                    <option value="unhealthy">Unhealthy</option>
                    <option value="advisory">Advisory</option>
                  </select>
                </label>
              </div>
              <div className="rule-card">
                <AlertTriangle size={17} />
                <div>
                  <b>Detection rule</b>
                  <p>
                    A detected episode requires consecutive hourly PM2.5 observations at or above the
                    configured unhealthy threshold for the minimum duration. Gaps can split or miss
                    episodes.
                  </p>
                </div>
                <code>config/thresholds.yml</code>
              </div>
              {visibleEpisodes.length ? (
                <div className="table-card">
                  <div className="table-scroll">
                    <table>
                      <thead>
                        <tr>
                          <th>LOCATION</th>
                          <th>START · MYT</th>
                          <th>END · MYT</th>
                          <th>DURATION</th>
                          <th>PEAK PM2.5</th>
                          <th>SEVERITY</th>
                        </tr>
                      </thead>
                      <tbody>
                        {visibleEpisodes.map((e) => (
                          <tr key={e.episode_id}>
                            <td>
                              <b>{e.location_name ?? e.location_id}</b>
                            </td>
                            <td className="observed">{time(e.started_at)}</td>
                            <td className="observed">{time(e.ended_at)}</td>
                            <td>{e.duration_hours} hours</td>
                            <td className="num">{fmt(e.peak_pm25)} µg/m³</td>
                            <td>
                              <Badge value={e.is_active ? "active" : e.severity} />
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              ) : (
                <Empty
                  title={episodes.length ? "No episodes match these filters" : "No episodes detected"}
                  detail="No qualifying threshold exceedances in available history. This is not a health or safety clearance."
                />
              )}
            </>
          )}

          {page === "health" && (
            <>
              <div className="page-head">
                <div>
                  <div className="eyebrow">OBSERVABILITY</div>
                  <h1>Can this data be trusted?</h1>
                  <p>Source checks, pipeline runs and observation coverage.</p>
                </div>
                <Badge value={health?.state ?? "unknown"} />
              </div>
              {error && (
                <div className="alert-panel" role="alert">
                  <AlertTriangle />
                  <span>{error}</span>
                  <button onClick={() => setRefresh((x) => x + 1)}>Retry</button>
                </div>
              )}
              {health && (
                <>
                  <div className="health-summary">
                    <div>
                      <span>PLATFORM STATE</span>
                      <Badge value={health.state} />
                    </div>
                    <div>
                      <span>LAST SUCCESSFUL RUN</span>
                      <b>
                        {health.latest_successful_run
                          ? time(health.latest_successful_run.finished_at)
                          : "No successful run"}
                      </b>
                    </div>
                    <div>
                      <span>STALE LOCATIONS</span>
                      <b>{health.stale_locations.length} locations</b>
                    </div>
                  </div>
                  <div className="section-heading">
                    <div>
                      <span className="eyebrow">OBSERVATION COVERAGE</span>
                      <h2>Freshness by location</h2>
                    </div>
                    <span className="unit-note">Trailing 24h · expected hourly readings</span>
                  </div>
                  {health.coverage.length ? (
                    <div className="coverage-grid">
                      {health.coverage.map((c) => (
                        <article className="coverage-card" key={c.location_id}>
                          <div>
                            <b>{c.location_name}</b>
                            <Badge value={c.state} />
                          </div>
                          <div className="coverage-big">
                            {fmt(c.coverage_pct, 0)}
                            <small>% coverage</small>
                          </div>
                          <div className="coverage-track">
                            <i
                              style={{
                                width: `${Math.max(0, Math.min(100, c.coverage_pct ?? 0))}%`,
                              }}
                            />
                          </div>
                          <small>Latest observed · {time(c.latest_observed_at)}</small>
                        </article>
                      ))}
                    </div>
                  ) : (
                    <Empty
                      title="Coverage is not available yet"
                      detail="Run the pipeline to calculate coverage from recent observations."
                    />
                  )}
                  <div className="below-grid">
                    <article className="panel">
                      <div className="panel-title">
                        <div>
                          <span className="eyebrow">UPSTREAM CHECKS</span>
                          <h3>Source status</h3>
                        </div>
                      </div>
                      {health.sources.length ? (
                        health.sources.slice(0, 12).map((s, i) => (
                          <div className="source-row" key={s.source + (s.location_id ?? "") + i}>
                            <i className="source-status-dot" />
                            <div>
                              <b>{s.source.replaceAll("_", " ")}</b>
                              <small>
                                {s.location_id ?? "all locations"} · checked {time(s.checked_at)}
                              </small>
                            </div>
                            <span className="source-records">{s.records_received} rows</span>
                            <Badge value={s.status} />
                          </div>
                        ))
                      ) : (
                        <div className="quiet-row">No source checks recorded.</div>
                      )}
                    </article>
                    <article className="panel">
                      <div className="panel-title">
                        <div>
                          <span className="eyebrow">PIPELINE</span>
                          <h3>Latest run</h3>
                        </div>
                      </div>
                      {health.latest_run ? (
                        <>
                          <div className="run-status">
                            <Badge value={health.latest_run.status ?? "unknown"} />
                            <span>{time(health.latest_run.started_at)}</span>
                          </div>
                          <div className="run-stats">
                            <div>
                              <b>{health.latest_run.records_fetched}</b>
                              <small>records fetched</small>
                            </div>
                            <div>
                              <b>{health.latest_run.records_rejected}</b>
                              <small>rejected</small>
                            </div>
                            <div>
                              <b>{health.latest_run.warning_count}</b>
                              <small>warnings</small>
                            </div>
                          </div>
                          {health.latest_run.error_message && (
                            <p className="safe-error">{health.latest_run.error_message}</p>
                          )}
                        </>
                      ) : (
                        <Empty title="No pipeline runs" detail="Run history will appear here." />
                      )}
                    </article>
                  </div>
                  <article className="panel run-history">
                    <div className="panel-title">
                      <div>
                        <span className="eyebrow">RUN HISTORY</span>
                        <h3>Recent pipeline runs</h3>
                      </div>
                    </div>
                    {health.pipeline_runs.length ? (
                      health.pipeline_runs.map((r) => (
                        <div className="source-row" key={r.run_id}>
                          <Badge value={r.status ?? "unknown"} />
                          <div>
                            <b>{time(r.started_at)}</b>
                            <small>
                              {r.records_fetched} rows /{" "}
                              {r.duration_seconds == null
                                ? "duration unavailable"
                                : fmt(r.duration_seconds, 1) + " sec"}{" "}
                              / {r.warning_count} warnings
                            </small>
                          </div>
                        </div>
                      ))
                    ) : (
                      <div className="quiet-row">No run history recorded.</div>
                    )}
                  </article>
                  {health.warnings.length > 0 && (
                    <article className="panel warnings">
                      <div className="panel-title">
                        <div>
                          <span className="eyebrow">QUALITY NOTES</span>
                          <h3>Warnings</h3>
                        </div>
                      </div>
                      {health.warnings.map((w, i) => (
                        <p key={i}>
                          <AlertTriangle size={14} />
                          {w}
                        </p>
                      ))}
                    </article>
                  )}
                </>
              )}
            </>
          )}

          {page === "method" && (
            <>
              <div className="page-head">
                <div>
                  <div className="eyebrow">HOW TO READ AIRWATCH</div>
                  <h1>Methods & limitations.</h1>
                  <p>What we collect, how values are shaped, and what they can say.</p>
                </div>
                <span className="count-chip">DOCUMENTED</span>
              </div>
              <div className="method-grid">
                <article className="method-card method-wide">
                  <span className="method-num">01 / SOURCES</span>
                  <h2>Grid estimates, clearly labeled.</h2>
                  <p>
                    Air-quality and weather observations are requested from Open-Meteo for
                    configured coordinates. Air-quality values are model-derived estimates for a grid
                    cell, not a nearby station measurement or official regulatory reading. Places close
                    together can fall in the same cell and show identical values.
                  </p>
                  <div className="method-tags">
                    <span>Open-Meteo Air Quality</span>
                    <span>Open-Meteo Weather</span>
                    <span>UTC timestamps</span>
                  </div>
                </article>
                <article className="method-card">
                  <span className="method-num">02 / PIPELINE</span>
                  <h2>Bronze → Silver → Gold</h2>
                  <p>
                    Source payloads belong in Bronze; normalized UTC records form Silver. Gold
                    tables summarize status, daily coverage and detected episodes.
                  </p>
                </article>
                <article className="method-card">
                  <span className="method-num">03 / SEVERITY</span>
                  <h2>Thresholds are configuration.</h2>
                  <p>
                    Categories use values in config/thresholds.yml. They are not a substitute for
                    Malaysian regulatory guidance.
                  </p>
                </article>
                <article className="method-card">
                  <span className="method-num">04 / WEATHER</span>
                  <h2>Association is not causation.</h2>
                  <p>
                    Weather is shown alongside pollution to support exploration. These relationships
                    are descriptive, not proof of why pollution changed.
                  </p>
                </article>
                <article className="method-card">
                  <span className="method-num">05 / FRESHNESS</span>
                  <h2>Missing stays missing.</h2>
                  <p>
                    Coverage uses expected hourly observations. Empty responses, stale locations and
                    source failures remain visible; absent readings are never zero-filled.
                  </p>
                </article>
                <article className="method-card model-card">
                  <span className="method-num">06 / MODEL EVALUATION</span>
                  <h2>Next-day PM2.5 category</h2>
                  {modelEvaluation ? (
                    <>
                      <p>
                        Status: <b>{modelEvaluation.model_status.replaceAll("_", " ")}</b> ·{" "}
                        {modelEvaluation.rows} consecutive daily pairs. Evaluation uses a date-ordered
                        holdout and prior-day inputs.
                      </p>
                      {modelEvaluation.model_status === "evaluated" && (
                        <div className="model-metrics">
                          <span>
                            ACCURACY <b>{fmt((modelEvaluation.accuracy ?? 0) * 100, 0)}%</b>
                          </span>
                          <span>
                            F1 <b>{fmt(modelEvaluation.f1, 2)}</b>
                          </span>
                          <span>
                            TEST OBSERVATIONS <b>{modelEvaluation.evaluation_rows} days</b>
                          </span>
                        </div>
                      )}
                    </>
                  ) : (
                    <p>
                      Evaluation appears after a pipeline run. Results stay unavailable until the
                      history supports a valid holdout.
                    </p>
                  )}
                  <small>Research output only; not a public forecast or health warning.</small>
                </article>
                <article className="method-card method-note">
                  <Factory size={19} />
                  <p>
                    MY AirWatch is an environmental monitoring and data-engineering project. It is
                    not a medical, emergency or regulatory alert system.
                  </p>
                </article>
              </div>
            </>
          )}

          <footer className={page === "home" ? "footer landing-shell-footer" : "footer"}>
            <span>MY AIRWATCH · LOCAL MONITORING PLATFORM</span>
            <span>UI timestamps: Asia/Kuala_Lumpur · API timestamps: UTC</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
