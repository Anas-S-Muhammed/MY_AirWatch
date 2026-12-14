import { useEffect, useMemo, useRef, useState } from "react";
import { Activity, MapPin, Search, Wind } from "lucide-react";
import L from "leaflet";
import type { LocationStatus, PollutantThresholds } from "../types/api";
import "leaflet/dist/leaflet.css";
import "./MalaysiaMap.css";
import "./MalaysiaMap.extra.css";

type Pollutant = "pm25" | "pm10";
type ThresholdBands = Partial<Record<Pollutant, PollutantThresholds>>;

const FALLBACK_BANDS: Record<Pollutant, PollutantThresholds> = {
  pm25: { advisory: 15, unhealthy: 35, severe: 55 },
  pm10: { advisory: 45, unhealthy: 150, severe: 250 },
};

export function classifyConcentration(
  value: number | null | undefined,
  pollutant: Pollutant,
  bands?: ThresholdBands
) {
  if (value == null) return "no-reading";
  const { advisory, unhealthy, severe } = bands?.[pollutant] ?? FALLBACK_BANDS[pollutant];
  return value >= severe ? "severe" : value >= unhealthy ? "high" : value >= advisory ? "elevated" : "lower";
}

function display(value: number | null | undefined) {
  return value == null || !Number.isFinite(value) ? "—" : value.toLocaleString("en-MY", { maximumFractionDigits: 1 });
}

function observedAt(value: string | null | undefined) {
  if (!value) return "No observation available";
  return new Intl.DateTimeFormat("en-MY", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kuala_Lumpur" }).format(new Date(value)) + " MYT";
}

function tooltipHtml(item: LocationStatus, pollutant: Pollutant, reading: number | null | undefined, stale: boolean) {
  const div = document.createElement("div");
  div.className = "air-map-tooltip";
  const title = document.createElement("strong");
  title.textContent = item.location_name;
  const value = document.createElement("span");
  value.textContent = `${pollutant === "pm25" ? "PM2.5" : "PM10"} ${display(reading)} µg/m³`;
  const freshness = document.createElement("span");
  freshness.textContent = `${stale ? "Stale · " : ""}${observedAt(item.latest_observed_at)}`;
  div.append(title, value, freshness);
  return div;
}

export default function MalaysiaMap({ locations, thresholds }: { locations: LocationStatus[]; thresholds?: ThresholdBands }) {
  const mapNode = useRef<HTMLDivElement>(null);
  const mapInstance = useRef<L.Map | null>(null);
  const markerLayer = useRef<L.LayerGroup | null>(null);
  const markersRef = useRef<Map<string, L.Marker>>(new Map());
  const [mapReady, setMapReady] = useState(false);
  const [basemapUnavailable, setBasemapUnavailable] = useState(false);
  const [pollutant, setPollutant] = useState<Pollutant>("pm25");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const validLocations = useMemo(() => locations.filter((item) => Number.isFinite(item.latitude) && Number.isFinite(item.longitude)), [locations]);
  const filtered = useMemo(() => validLocations.filter((item) => item.location_name.toLowerCase().includes(query.trim().toLowerCase())), [query, validLocations]);
  const selected = validLocations.find((item) => item.location_id === selectedId) ?? null;

  useEffect(() => {
    if (!mapNode.current || mapInstance.current) return;
    let disposed = false;
    let tileLoaded = false;
    const map = L.map(mapNode.current, { zoomControl: false, scrollWheelZoom: true, minZoom: 4, maxZoom: 13, preferCanvas: true });
    map.setView([4.2, 109.1], 5.2);
    void fetch(`${import.meta.env.BASE_URL}data/malaysia.geojson`).then((response) => response.ok ? response.json() : null).then((outline) => {
      if (disposed) { map.remove(); return; }
      if (outline) {
        const boundary = L.geoJSON(outline, { style: { color: "#83b5a6", opacity: 0.9, weight: 1.2, fillColor: "#28584f", fillOpacity: 0.34 } }).addTo(map);
        map.fitBounds(boundary.getBounds(), { padding: [46, 46] });
        map.setZoom(map.getZoom() + 0.7);
      } else {
        setBasemapUnavailable(true);
      }
    }).catch(() => { if (!disposed) setBasemapUnavailable(true); });
    const tiles = L.tileLayer(import.meta.env.VITE_MAP_TILE_URL ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    });
    const tileLoadTimer = window.setTimeout(() => { if (!tileLoaded) setBasemapUnavailable(true); }, 5000);
    tiles.once("tileload", () => { tileLoaded = true; window.clearTimeout(tileLoadTimer); setBasemapUnavailable(false); });
    tiles.on("tileerror", () => { if (!tileLoaded) setBasemapUnavailable(true); });
    tiles.addTo(map);
    markerLayer.current = L.layerGroup().addTo(map);
    const regionLabels = L.layerGroup().addTo(map);
    for (const region of [{ name: "PENINSULAR MALAYSIA", point: [4.1, 102.1] as [number, number] }, { name: "SABAH + SARAWAK", point: [4.8, 114.4] as [number, number] }]) {
      L.marker(region.point, { interactive: false, icon: L.divIcon({ className: "region-label-icon", html: `<span>${region.name}</span>`, iconSize: [150, 20], iconAnchor: [75, 10] }) }).addTo(regionLabels);
    }
    L.control.zoom({ position: "bottomright" }).addTo(map);
    mapInstance.current = map;
    setMapReady(true);
    window.setTimeout(() => map.invalidateSize(), 120);
    return () => {
      disposed = true;
      window.clearTimeout(tileLoadTimer);
      mapInstance.current?.remove();
      mapInstance.current = null;
      markerLayer.current = null;
      markersRef.current.clear();
    };
  }, []);

  useEffect(() => {
    if (!mapReady || !markerLayer.current) return;
    const layer = markerLayer.current;
    const markers = markersRef.current;
    const existing = new Set(markers.keys());
    const rendered = new Set<string>();
    for (const item of filtered) {
      if (item.latitude == null || item.longitude == null) continue;
      const id = item.location_id;
      rendered.add(id);
      const reading = pollutant === "pm25" ? item.pm25 : item.pm10;
      const category = classifyConcentration(reading, pollutant, thresholds);
      const stale = item.status === "stale";
      const selected = selectedId === id;
      const icon = L.divIcon({ className: "air-marker-wrap", html: `<span class="air-marker ${category}${stale ? " is-stale" : ""}${selected ? " is-selected" : ""}"><i></i></span>`, iconSize: [30, 30], iconAnchor: [15, 15] });
      let marker = markers.get(id);
      if (marker) {
        marker.setLatLng([item.latitude, item.longitude]);
        marker.setIcon(icon);
        marker.unbindTooltip();
        marker.bindTooltip(() => tooltipHtml(item, pollutant, reading, stale), { direction: "top", offset: [0, -10], opacity: 1 });
      } else {
        marker = L.marker([item.latitude, item.longitude], { icon, title: item.location_name }).addTo(layer);
        marker.bindTooltip(() => tooltipHtml(item, pollutant, reading, stale), { direction: "top", offset: [0, -10], opacity: 1 });
        marker.on("click", () => setSelectedId(id));
        markers.set(id, marker);
      }
      if (selected) marker?.openTooltip();
    }
    for (const id of existing) {
      if (!rendered.has(id)) {
        const marker = markers.get(id);
        marker?.remove();
        markers.delete(id);
      }
    }
  }, [filtered, mapReady, pollutant, selectedId, thresholds]);

  const reportingCount = validLocations.filter((item) => (pollutant === "pm25" ? item.pm25 : item.pm10) != null).length;

  return <section className="map-explorer" aria-label="Malaysia air quality map explorer">
    <div className="map-heading">
      <div><span className="eyebrow">NATIONAL COVERAGE · PENINSULAR + EAST MALAYSIA</span><h1>Read the landscape.</h1><p>Explore available model estimates by configured location. Select a marker for its latest value and source time.</p></div>
      <div className="map-source"><i /> OPEN-METEO · GRID ESTIMATES</div>
    </div>
    <div className="map-toolbar">
      <div className="map-metric"><span>LOCATIONS</span><b>{validLocations.length.toString().padStart(2, "0")}</b></div>
      <div className="map-metric"><span>WITH {pollutant === "pm25" ? "PM2.5" : "PM10"} DATA</span><b>{reportingCount.toString().padStart(2, "0")}<small> / {validLocations.length.toString().padStart(2, "0")}</small></b></div>
      <div className="map-tabs" aria-label="Select pollutant layer"><button className={pollutant === "pm25" ? "selected" : ""} onClick={() => setPollutant("pm25")}>PM2.5</button><button className={pollutant === "pm10" ? "selected" : ""} onClick={() => setPollutant("pm10")}>PM10</button></div>
      <label className="map-search"><Search size={16}/><input aria-label="Search locations" placeholder="Find a location" value={query} onChange={(event) => setQuery(event.target.value)}/><kbd>⌕</kbd></label>
    </div>
    <div className="map-workspace">
      <div className="map-canvas-frame"><div ref={mapNode} className="map-canvas" role="application" aria-label="Interactive map of Malaysia with air-quality locations" />
        <div className="map-legend"><span className="legend-heading">PM CONCENTRATION <small>µg/m³</small></span><span><i className="lower"/> Below advisory</span><span><i className="elevated"/> Advisory range</span><span><i className="high"/> Unhealthy range</span><span><i className="severe"/> Severe range</span><span><i className="no-reading"/> No reading</span><span><i className="stale-mark"/> Stale reading</span></div>
        {basemapUnavailable && <div className="basemap-status" role="status">Background tiles unavailable · local outline and location data remain available</div>}
        <div className="map-integrity"><Activity size={13}/> Point values only · no interpolated surface</div>
      </div>
      <aside className="map-locations-panel">
        <div className="locations-panel-head"><div><span className="eyebrow">MONITORING NETWORK</span><h2>Locations <span>{filtered.length}</span></h2></div><Wind size={17}/></div>
        <div className="location-list">{filtered.map((item) => {const reading = pollutant === "pm25" ? item.pm25 : item.pm10;const category = classifyConcentration(reading, pollutant, thresholds);return <button key={item.location_id} className={`location-item${selectedId === item.location_id ? " active" : ""}`} aria-pressed={selectedId === item.location_id} aria-label={`${item.location_name}: ${category}, status ${item.status}`} onClick={() => {setSelectedId(item.location_id);if(item.latitude != null && item.longitude != null)mapInstance.current?.flyTo([item.latitude, item.longitude], 8, { duration: 0.7 });}}><i className={`location-status ${category}${item.status === "stale" ? " stale" : ""}`}/><span className="location-copy"><b>{item.location_name}</b><small>{item.status} · {item.freshness_hours == null ? "time unavailable" : `${display(item.freshness_hours)}h old`}</small></span><span className="location-reading">{display(reading)}<small>µg/m³</small></span></button>})}{filtered.length === 0 && <p className="map-empty"><MapPin size={17}/> No configured locations match “{query}”.</p>}</div>
        {selected && <div className="map-selection"><span className="eyebrow">SELECTED LOCATION</span><h3>{selected.location_name}</h3><div className="selection-value"><b>{display(pollutant === "pm25" ? selected.pm25 : selected.pm10)}</b><span>{pollutant === "pm25" ? "PM2.5" : "PM10"}<small>µg/m³</small></span></div><p>Last source observation<br/><strong>{observedAt(selected.latest_observed_at)}</strong></p><button onClick={() => window.dispatchEvent(new CustomEvent("airwatch:open-trends", { detail: selected.location_id }))}>Explore its history <span>↗</span></button></div>}
      </aside>
    </div>
    <p className="map-disclaimer">Open-Meteo air-quality values are gridded atmospheric model estimates, not measurements from regulatory ground stations. Country outline: Natural Earth 1:110m, public domain. Background tiles: © OpenStreetMap contributors.</p>
  </section>;
}
