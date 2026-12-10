# Backend user guide — Application Phase 1B

## Start

```powershell
cd "E:\ugi major project"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Or run `scripts\start_backend.ps1`. Stop with `Ctrl+C`. Swagger: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs); ReDoc: `/redoc`; OpenAPI: `/openapi.json`.

The service reads local verified files only. It does not authenticate Earth Engine or make outbound requests. Readiness is separate at `/api/v1/ready`.

## Example requests

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/v1/project/summary
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/geometry/grids?region=clement_town'
Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/forecasts/availability?region=clement_town&model=ridge_regression&horizon_hours=24'
```

Copy exact timezone-aware UTC issue and target timestamps from availability before requesting a forecast map or summary. Join values to static polygons by `grid_id`. Treat missing observations as no-data. Vegetation maps require region, exact date and `NDVI`, `NDBI` or `NDWI`. Historical APIs accept `acquisition`, `monthly`, `yearly` or `seasonal`. Archived inference accepts `record_id` and a trained model ID; it replays validation features and does not return target LST.

## Demonstration and limitations

Use the Clement Town Ridge 24-hour selection dated 2026-05-17 from availability; report 400 assigned and available cells, then clearly label actual LST and error as retrospective validation outcomes. Follow with an accepted NDVI observation and saved model comparison.

Errors use `{status:"error",error:{code,message}}`. Invalid request shape is 422, unknown resource/selection 404, invalid semantic filter 400, and unavailable artifacts 503. CORS defaults to localhost and 127.0.0.1 on port 5173 only. LST is not air temperature or a validated human heat-health risk score. Spectral indices are proxies. Historical measurements are intermittent satellite acquisitions.

## React frontend

Install and run the local dashboard from `frontend/` with `npm ci` and `npm run dev`. The Vite development proxy is configured for the current workstation's API at `127.0.0.1:8001`; if that backend port is changed, update `frontend/vite.config.ts`. The workspace already had an unidentified service on port 8000, so Phase 1C left it running and started the current source on 8001. Frontend production build, focused Biome lint and unit-test commands are `npm run build`, `npm run lint`, and `npm test`.
