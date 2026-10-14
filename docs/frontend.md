# Frontend

The dashboard is a React 18 + TypeScript + Vite app under `frontend/`. It uses typed API interfaces in `src/types`, an abortable fetch client in `src/lib`, reusable visual states, Recharts for pollutant trends, and a lazily initialized Leaflet map for configured Malaysian locations. The UI is designed for operational use at desktop and mobile widths.

## Run

Start the API from the repository root, then in `frontend/`:

```bash
npm ci
cp .env.example .env
npm run dev
```

Open http://localhost:3000. Configure `VITE_API_BASE_URL` for a non-default API origin. `VITE_MAP_TILE_URL` can select another compatible XYZ raster tile template; the default OpenStreetMap basemap requires network access and displays required contributor attribution. There are no frontend database credentials.

## Quality checks

```bash
npm run lint
npm run typecheck
npm test -- --run
npm run build
```

The editorial landing view shows API-backed coverage, data freshness, and a locally rendered Malaysia outline, with entry points into the analytical workspace. The dashboard shows skeletons while loading, retryable API errors, empty observation states, and stale/degraded badges from API state. The national map covers Peninsular Malaysia and East Malaysia, supports PM2.5/PM10 selection, location search, marker selection, and links selected locations into the trend view. Marker colors use the configured advisory bands; stale readings are visibly muted and timestamped. Map values are location points only, not an interpolated surface. Timestamps are displayed in Asia/Kuala_Lumpur; API values remain UTC. All observations come from the API; no sample readings are bundled.

The root Compose file serves a static production build with Nginx on port 3000. To capture a portfolio screenshot, start Compose after a successful pipeline run, visit the Overview at desktop width, then capture Trends and Data health with visible source timestamps.
