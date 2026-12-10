# Urban Green API (Node.js + Express + PostGIS)

REST API between the PostgreSQL/PostGIS database and the React + Leaflet dashboard.
Methodology section 4.8 of the synopsis specifies Node.js/Express (the requirements section says FastAPI;
confirm with your supervisor which one the report should state).

## Run it

```bash
# 1. database (from the project root; see the main README for loading data)
psql urban_green -f database/schema.sql
psql urban_green -v api_password='choose-a-strong-password' -f database/api_role.sql

# 2. API
cd backend
npm install
cp .env.example .env        # then edit DATABASE_URL (use the ugi_api user) and ADMIN_API_KEY
npm start                   # http://localhost:4000/api
npm test                    # 29 tests against your real database
```
`GET http://localhost:4000/api` lists every endpoint. `GET /api/health` checks the database.
Needs Node 18 or newer.

## Endpoints

All responses are JSON `{ "data": ..., "meta": ... }`; map layers are GeoJSON. `year` defaults to the latest year.

| Endpoint | What it gives the dashboard |
|---|---|
| `GET /api/cities`, `/api/cities/:id` | city, bounding box, zone count, years available |
| `GET /api/cities/:id/zones?year=&min_risk=&rec_type=&has_anomaly=&bbox=&format=` | **the map layer**: every zone with NDVI, LST, risk, recommendation (GeoJSON, or `json`/`csv`) |
| `GET /api/cities/:id/summary` | yearly trend: average NDVI/LST, vegetated area (line charts) |
| `GET /api/cities/:id/stats?year=&metrics=` | min / p10 / median / p90 / max for map legends and histograms |
| `GET /api/cities/:id/environmental?year=\|all&fields=&zone_id=` | raw readings for scatter plots (NDVI vs LST) |
| `GET /api/cities/:id/changes?from=&to=&significant=&change_class=&format=` | historical change detection, GeoJSON optional |
| `GET /api/cities/:id/heat-risk?year=&top=` | zones per risk class, hottest zones, active model, accuracy |
| `GET /api/cities/:id/recommendations?year=&rec_type=&limit=&format=` | ranked planting sites with reasons (GeoJSON/CSV for NGOs) |
| `GET /api/cities/:id/anomalies?year=&status=&severity=&format=` | sudden green-cover loss alerts |
| `GET /api/cities/:id/regression` | NDVI-LST regression results |
| `GET /api/zones/locate?lon=&lat=` | zone under a map click, with full detail |
| `GET /api/zones/:id`, `/api/zones/:id/timeseries` | zone detail panel and its history chart |
| `GET /api/anomalies/:id` | one alert |
| `PATCH /api/anomalies/:id` | **the only write**: record the field-check result (`status`, `reviewer_notes`); needs `x-api-key` |
| `GET /api/models`, `/api/models/active` | model, honest accuracy numbers, feature importance |

Errors are always `{ "error": { "code", "message" } }`: 400 bad parameter, 401 wrong key, 404 not found
(with the available years or pairs), 429 rate limited, 503 database down.

## Using it from Leaflet

```js
const API = 'http://localhost:4000/api';
const COLORS = { Low: '#2a9d8f', Medium: '#e9c46a', High: '#f4a261', 'Very High': '#d62828' };

const zones = await (await fetch(`${API}/cities/1/zones?year=2025`)).json();
L.geoJSON(zones, {
  style: (f) => ({ fillColor: COLORS[f.properties.risk_level], fillOpacity: 0.7, weight: 0.3, color: '#555' }),
  onEachFeature: (f, layer) => layer.on('click', async () => {
    const { data } = await (await fetch(`${API}/zones/${f.properties.zone_id}`)).json();
    // show data.current, data.recommendation, data.anomalies in your side panel
  }),
}).addTo(map);
```
Set `CORS_ORIGINS` in `.env` to the address your React app runs on.

## Security: what is in place

- **Least-privilege database user** (`database/api_role.sql`): the API can read everything and change only an
  anomaly's `status` and `reviewer_notes`. Even a bug or leaked password cannot delete or alter your results.
- **No SQL built from user input.** Values are always bound parameters; column names and enum values are matched
  against fixed lists (`lookups.js`). The tests include injection attempts.
- **The one write endpoint is locked** behind `ADMIN_API_KEY` (constant-time comparison) and is disabled entirely
  if the key is empty. Never put this key in front-end code; use it from a trusted admin tool or server.
- CORS limited to your origins, rate limiting (300 requests/min/IP by default), request size limit, helmet headers,
  query time limit (15 s), and error responses that never leak stack traces or connection details.
- CSV exports neutralise spreadsheet formula injection.

## Deploying

Any Node host works (Render, Railway, a VPS). Use a managed PostgreSQL that supports PostGIS (Supabase, Neon,
Railway, or your own). Set the environment variables from `.env.example`; set `TRUST_PROXY=1` behind a proxy.
Put the API behind HTTPS before exposing the PATCH endpoint.

## Notes

- Heat-risk classes are relative to each year, so trend charts should use `/summary` (average and 90th-percentile LST).
- `est_cooling_c` and anomaly alerts are leads and estimates, not proof. The API repeats this in `meta.note`.
- Lookups (years per city) are cached for 30 s (`CACHE_TTL_MS`); after re-loading data wait that long or restart.
