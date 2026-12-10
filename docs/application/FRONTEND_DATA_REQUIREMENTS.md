# Frontend data requirements — Application Phase 1C

**Implemented frontend contract for the Phase 1B API.** React/Vite/TypeScript, Tailwind, React Leaflet and Recharts are implemented under `frontend/`. Forecast labels say “Archived validation”; actual LST is retrospective, not a live forecast. The label is clear-sky daytime Landsat LST, not air temperature or validated heat-health risk. Real response samples and OpenAPI are saved in `data/demo/backend_v1/`.

## Overview (priority 1)
- Project summary, six-region/2,400-cell map, nominal 100 m grid and separately stated authoritative region area.
- Historical acquisition coverage, forecast row/split counts, six-method validation comparison, and documented recommendation roles.
- Use `overview/dashboard_summary.json`, region catalog, and model registry. Label validation metrics and test-lock status.

## LST forecasting (priority 1)
- Region, model, acquisition date and 24/48/72-hour controls populated only from availability metadata.
- Leaflet layers for prediction, retrospective actual, signed error and absolute error with fixed comparable domains and neutral no-data.
- Coverage counts/percentages and grid-cell inspection; no-data remains absent, never zero/interpolated.
- Actual target is explicitly retrospective. A missing geometry endpoint is a data-not-ready state.

## Vegetation monitoring (priority 1)
- Observed date selector; maps for NDVI/NDBI/NDWI, quality-valid coverage and region summaries.
- Explain indices as spectral proxies, not percent tree cover, exact built-up fraction or direct soil moisture.

## AI model analytics (priority 1)
- Phase 1/2 metrics, rolling temporal folds, training/validation gaps, residuals and model-specific feature importance.
- Explain R² is not percentage accuracy and importance is not causal; label seven-acquisition validation results as preliminary.

## Historical analysis (priority 2)
- Acquisition-balanced Landsat and Sentinel-2 trends, region comparisons, coverage by acquisition/month/year and visible missing periods.
- Do not imply continuous daily measurements; no test-period targets are included.

## Shared visual behavior
- Dates are filtered by exact available combinations. Store UTC and render Asia/Kolkata display dates where relevant.
- LST uses one consistent temperature palette across comparable layers; signed error uses a diverging palette centered at zero; missing data use neutral gray/transparent styling.
- Show source, quality, observation/forecast mode, coverage and limitations next to charts/maps.
- Implemented stack: React + Vite + TypeScript + Tailwind; React Leaflet; Recharts; Python FastAPI/Pydantic reads the manifest and local Parquet/GeoJSON. PostgreSQL/PostGIS and live forecasting remain deferred.

## Implemented user routes

`/` overview; `/forecast` archived map and cell inspection; `/vegetation` accepted NDVI/NDBI/NDWI observations; `/models` validation analytics; `/historical` acquisition-balanced Landsat and index history; `/prediction-lab` saved-model inference on an approved validation record. Each view queries the API; there are no scientific placeholder values or embedded mock responses. The default map omits basemap tiles; OpenStreetMap tiles are an explicit optional layer.

The prediction lab requires the optional exact filters on `GET /api/v1/models/predictions/sample`: `horizon_hours`, `target_acquisition_time_utc`, `grid_id`, and `record_id`. These are backward-compatible and keep record lookup on the validation partition. Their behavior is covered by the integration regression test.
