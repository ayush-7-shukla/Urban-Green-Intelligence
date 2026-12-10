# Manual verification guide

1. Open `data/app/v1/APP_DATA_MANIFEST.json`; all listed SHA-256 checksums were verified. The manifest contains 79 artifacts including all eight authoritative GeoJSON files.
2. Open `data/app/v1/geometry/study_regions.geojson` and `grid_100m.geojson` in QGIS. Coordinates are WGS84 longitude/latitude; projected quality measurements use EPSG:32644. Confirm six regions and 2,400 grid IDs (400 each). No cells were clipped.
3. Compare the six files in `data/app/v1/geometry/regions/` with their subsets of `grid_100m.geojson`; each has 400 exact feature/property/geometry matches.
4. Open `reports/figures/app_phase1a/clement_town_ridge_24h_archived_validation.png` for the actual archived Clement Town Ridge 24-hour predicted-LST map and Celsius legend.
5. Inspect `data/app/v1/samples/forecast_sample.csv`, `map_response_sample.json`, and `grid_inspection_sample.json`; compare IDs and actual/predicted values with `forecasting/archived_validation_predictions.parquet`.
6. Model metrics are retrospective validation results. The actual target is not available at forecast issue time. The final test remains locked and was not opened.
7. The API contract is a proposed Phase 1B specification only; no backend or frontend has been implemented.
