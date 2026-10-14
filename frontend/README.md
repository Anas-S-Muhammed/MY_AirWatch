# MY AirWatch frontend

React, TypeScript and Vite client for the FastAPI environmental monitoring API.

## Run locally

1. Start the API from the repository root: `uvicorn app.api:app --reload --port 8000`.
2. In this directory, install and start the frontend:

```bash
npm ci
cp .env.example .env
npm run dev
```

Open http://localhost:3000. On Windows PowerShell use `Copy-Item .env.example .env`. Set `VITE_API_BASE_URL` to the API origin if it is not http://localhost:8000. `VITE_MAP_TILE_URL` selects the public tile template; the default uses OpenStreetMap raster tiles with visible contributor attribution. The frontend has no database access and contains no API credentials.

## Quality checks

```bash
npm run lint
npm run typecheck
npm test -- --run
npm run build
```

The dashboard shows loading, API error, no-observation, degraded and stale states. Charts, tables and the Malaysia location map are populated from `/api/v1`; no sample air-quality values are bundled. Map markers show configured location points and concentration bands, not an interpolated surface. Displayed times use Asia/Kuala_Lumpur while API times stay UTC.
