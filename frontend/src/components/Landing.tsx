import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowRight, ArrowUpRight, BarChart3, Cloud, Map, ShieldCheck, Wind } from "lucide-react";
import type { Overview } from "../types/api";
import "./Landing.css";
import "./Landing.extra.css";

type Page = "overview" | "map" | "trends" | "episodes" | "health" | "method";
type Outline = { geometry?: { type: "MultiPolygon"; coordinates: Array<Array<Array<[number, number]>>> } };
const view = { west: 99, east: 121, south: 0, north: 8 };

function project(longitude: number, latitude: number) {
  return { x: 8 + ((longitude - view.west) / (view.east - view.west)) * 344, y: 8 + ((view.north - latitude) / (view.north - view.south)) * 124 };
}

function formatTime(value: string | null | undefined) {
  if (!value) return "Awaiting first observation";
  return new Intl.DateTimeFormat("en-MY", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kuala_Lumpur" }).format(new Date(value)) + " MYT";
}

export default function Landing({ overview, loading, error, onRetry, onNavigate }: { overview: Overview | null; loading: boolean; error: string; onRetry: () => void; onNavigate: (page: Page) => void }) {
  const [outline, setOutline] = useState<string[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    void fetch(`${import.meta.env.BASE_URL}data/malaysia.geojson`, { signal: controller.signal })
      .then((response) => response.ok ? response.json() as Promise<Outline> : null)
      .then((feature) => {
        if (!feature?.geometry) return;
        const paths = feature.geometry.coordinates.flatMap((polygon) => polygon.map((ring) => ring.map(([longitude, latitude], index) => {
          const point = project(longitude, latitude);
          return `${index === 0 ? "M" : "L"}${point.x.toFixed(1)},${point.y.toFixed(1)}`;
        }).join(" ") + " Z"));
        setOutline(paths);
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  const latestObservation = useMemo(() => overview?.locations.filter((location) => location.latest_observed_at).sort((left, right) => new Date(right.latest_observed_at!).getTime() - new Date(left.latest_observed_at!).getTime())[0] ?? null, [overview]);
  const locations = overview?.locations ?? [];
  const staleCount = locations.filter((location) => location.status === "stale").length;
  const availableCount = locations.filter((location) => location.pm25 != null).length;

  return <main className="landing-page">
    <div className="landing-topline"><span><i/> INDEPENDENT ENVIRONMENTAL INTELLIGENCE</span><span>MALAYSIA <b>·</b> 01 / AIR QUALITY</span></div>
    {error && <div className="landing-error" role="alert"><div><b>AirWatch data is unavailable</b><span>{error}</span></div><button onClick={onRetry}>Retry</button></div>}
    <section className="landing-hero">
      <div className="landing-copy">
        <span className="landing-kicker"><Wind size={13}/> A clearer view of the air around us</span>
        <h1>See the air<br/>between <em>us.</em></h1>
        <p className="landing-intro">MY AirWatch brings air-quality and weather patterns across Malaysia into one honest, explorable picture.</p>
        <div className="landing-actions"><button className="landing-primary" onClick={() => onNavigate("overview")}>Enter the monitor <ArrowRight size={16}/></button><button className="landing-secondary" onClick={() => onNavigate("map")}>Explore the map <Map size={15}/></button></div>
        <div className="landing-trust"><ShieldCheck size={15}/><span>Every value is timestamped. Model estimates stay labelled as model estimates.</span></div>
      </div>
      <div className="landing-visual">
        <div className="visual-top"><span><i/> MALAYSIA · LOCATION OVERVIEW</span><span>{loading ? "SYNCING" : overview?.state?.toUpperCase() ?? "NO DATA"}</span></div>
        <svg className="landing-map" viewBox="0 0 360 140" role="img" aria-label="Map outline of Peninsular Malaysia and East Malaysia with configured monitoring locations">
          <defs><pattern id="landing-grid" width="14" height="14" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r=".8" fill="#8bbbae" opacity=".32"/></pattern><linearGradient id="land-fill" x1="0" x2="1" y1="0" y2="1"><stop offset="0" stopColor="#60b99a" stopOpacity=".38"/><stop offset="1" stopColor="#5cafa2" stopOpacity=".12"/></linearGradient></defs>
          <rect width="360" height="140" fill="url(#landing-grid)"/>
          {outline.map((path, index) => <path key={index} d={path} fill="url(#land-fill)" stroke="#82cbb2" strokeWidth=".7" strokeLinejoin="round"/>)}
          {locations.map((location) => { if (location.latitude == null || location.longitude == null) return null; const point = project(location.longitude, location.latitude); return <g key={location.location_id} className={`landing-dot ${location.status === "stale" ? "stale" : ""}`}><circle cx={point.x} cy={point.y} r="5.5"/><circle cx={point.x} cy={point.y} r="1.6"/><title>{location.location_name}: {location.pm25 == null ? "no PM2.5 value" : `${location.pm25.toFixed(1)} µg/m³`}</title></g>; })}
        </svg>
        <div className="visual-bottom"><span>POINT READINGS <b>·</b> NO INTERPOLATION</span><span>{locations.length} CONFIGURED LOCATIONS</span></div>
        <div className="visual-readout"><span>LATEST AVAILABLE OBSERVATION</span><b>{latestObservation?.location_name ?? "No location data yet"}</b><small>{formatTime(latestObservation?.latest_observed_at)}</small></div>
      </div>
    </section>
    <section className="landing-data" aria-label="Data availability summary">
      <div><span>CONFIGURED LOCATIONS</span><b>{loading && !overview ? "—" : locations.length.toString().padStart(2, "0")}</b><small>Across Peninsular and East Malaysia</small></div>
      <div><span>WITH PM2.5 DATA</span><b>{loading && !overview ? "—" : `${availableCount.toString().padStart(2, "0")} / ${locations.length.toString().padStart(2, "0")}`}</b><small>{staleCount ? `${staleCount} observations currently stale` : "Latest available source coverage"}</small></div>
      <div><span>HIGHEST RECENT PM2.5</span><b>{overview?.highest_pm25 == null ? "—" : <>{overview.highest_pm25.toFixed(1)}<i> µg/m³</i></>}</b><small>{overview?.highest_pm25 == null ? "No fresh reading to report" : "Freshest reporting locations only"}</small></div>
      <button className="data-link" onClick={() => onNavigate("health")}>Read the data health <ArrowUpRight size={14}/></button>
    </section>
    <section className="landing-capabilities"><div className="capabilities-title"><span>01 — WHAT YOU CAN EXPLORE</span><h2>From a place<br/>to a pattern.</h2></div><div className="capability-list">
      <button onClick={() => onNavigate("map")}><span className="capability-icon"><Map size={18}/></span><span><b>See the national picture</b><small>Move between locations and inspect the latest available pollutant estimates.</small></span><ArrowUpRight size={15}/></button>
      <button onClick={() => onNavigate("trends")}><span className="capability-icon"><BarChart3 size={18}/></span><span><b>Follow the change</b><small>Explore actual hourly observations with missing periods left visible.</small></span><ArrowUpRight size={15}/></button>
      <button onClick={() => onNavigate("episodes")}><span className="capability-icon"><Cloud size={18}/></span><span><b>Understand unusual events</b><small>Inspect sustained threshold exceedances with their duration and evidence.</small></span><ArrowUpRight size={15}/></button>
    </div></section>
    <footer className="landing-footer"><span>MY AIRWATCH <b>·</b> AN OPEN DATA ENGINEERING PROJECT</span><button onClick={() => onNavigate("method")}>Sources, methods & limits <ArrowDown size={13}/></button></footer>
  </main>;
}
