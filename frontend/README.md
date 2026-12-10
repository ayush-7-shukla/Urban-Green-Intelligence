# Urban Green Intelligence frontend

React 19, TypeScript, Vite, Tailwind CSS 4, React Router, TanStack Query, React Leaflet, Recharts and Lucide power the local Phase 1C dashboard.

## Start locally

From PowerShell in this directory:

```powershell
npm ci
npm run dev
```

Open `http://127.0.0.1:5173/`. The Vite proxy sends `/api/*` and `/health` to `http://127.0.0.1:8001`; start the API from the project root with:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

The backend reads verified local project artifacts and saved Phase 2 models. It does not make external calls. The local source backend and Vite proxy use port 8001; port 8000 may be occupied by an unrelated service and is left untouched. If changing ports, update the backend UGI_PORT, scripts/start_backend.ps1, and vite.config.ts together.

For a fixed API origin, copy `.env.example` to `.env.local` and set `VITE_API_BASE_URL` to `/api/v1` for the proxy or a local API URL. Do not put credentials in frontend variables.

## Pages

- `/` overview, six study regions and validation summary
- `/forecast` archived forecast map, coverage, grid details and export
- `/vegetation` accepted Sentinel-2 NDVI, NDBI and NDWI observations
- `/models` validation metrics, Phase 1/2, temporal CV and feature importance
- `/historical` acquisition-balanced Landsat and Sentinel-2 summaries
- `/prediction-lab` saved model replay on one approved validation record

Maps render offline without tiles. The optional OpenStreetMap basemap is user-triggered and requires network access. Data layers come from the local API and retain explicit no-data, coverage and retrospective-validation states.

## Quality commands

```powershell
npm run lint
npm test
npm run build
```

Biome lint is configured for unused imports and unreachable code; strict TypeScript and the production build provide the broader compile check. Unit tests cover API errors/query handling, no-data classification and grid joins, and loading/error/empty UI states.
