# Proposed API contract — Application Phase 1B

**Status: implemented and integration-tested, Application Phase 1B.** OpenAPI is served at `/openapi.json`; frontend examples are in `data/demo/backend_v1/`. Forecast endpoints return `Archived validation forecast demonstration`. Actual LST is retrospective and is never an inference input. The test split is excluded.

Implementation uses `/api/v1`. Route groups cover health/readiness, project, geometry, forecasts, vegetation, historical analysis, model analytics, archived inference, and Heat Risk. See `reports/heat_risk_v1/openapi.json` for the generated live schema. Responses use `{status,data,metadata}`, except standard GeoJSON and saved model metric documents. Errors use `{status:"error",error:{code,message,details?}}`. Query timestamps are timezone-aware and exact. Key paths include `/api/v1/forecasts/map`, `/api/v1/heat-risk/map`, and `/api/v1/inference/archived`.

Current genuine example combination: `Clement Town`, `2026-05-17T05:17:34.218000+00:00`, 24 h, Ridge; 400/400 cells (100.0% coverage). Example grid `G100_2105_33510` with predicted LST 36.7784792941494 °C. The eight authoritative GeoJSON files are now available under `data/app/v1/geometry/` and passed local spatial and prediction-join validation.

## Endpoints

| Method | Path | Purpose | Query/body | Response | Source | Validation | Empty/errors | Cache |
|---|---|---|---|---|---|---|---|---|
| GET | /api/health | Process/data readiness | none | {status, app_data_version} | manifest and health check | No authentication data; no source target reads | 200 ready or 503 data unavailable | short TTL |
| GET | /api/project/summary | Verified overview statistics | none | dashboard_summary.json | static app metadata | None | 200 JSON | 10 min |
| GET | /api/regions | Region catalog | none | region_id, name, slug, count, bounds | region_catalog.json | slug is one of six catalog regions | 200 [] only if catalog missing; otherwise six | 1 day |
| GET | /api/regions/{region_id} | One region and nominal/projected area metadata | region_id | region metadata | region_catalog.json | known ID/slug only | 404 unknown region | 1 day |
| GET | /api/geometry/regions | Return original study polygons | format=geojson | FeatureCollection | geometry/study_regions.geojson | 6 original geometries; WGS84 GeoJSON | 503 only if packaged geometry is missing/invalid; never return substitute | 1 day |
| GET | /api/geometry/grids | Return cell polygons, optionally bbox | region_id?, bbox? | FeatureCollection | geometry/grid_100m.geojson | region/bbox filters; preserve original full cells | 503 only if packaged geometry is missing/invalid; 400 invalid bbox | 1 day |
| GET | /api/geometry/grids/{region_id} | Region-specific full-cell polygons | region_id | FeatureCollection | geometry/regions/{slug}.geojson | known region; no clipping | 503 only if packaged geometry is missing/invalid; 404 unknown | 1 day |
| GET | /api/forecast/availability | Enumerate supported date/model/horizon/region combinations | region?, model?, horizon_hours? | availability rows incl coverage | forecasting/availability_matrix.json | validate catalog values; return only observed combos | 200 [] for unsupported filters | 5 min |
| GET | /api/forecast/map | Grid values for a verified filter combination | region, target date, horizon, model | mode, available/expected cells, cells[{grid_id,value}] | archived_validation_predictions.parquet | exact advertised combo; no missing-value filling | 200 empty cells with 0 coverage or 400 bad filters | 5 min |
| GET | /api/forecast/summary | Regional metrics/coverage for selected combination | region?, date?, horizon?, model? | coverage and summary statistics | coverage_summary.csv | metrics computed on present rows only | 200 empty result for unavailable filters | 5 min |
| GET | /api/forecast/grid/{grid_id} | Grid forecast and retrospective validation details | grid_id, model?, horizon?, date? | feature, actual, prediction, errors, issue/target times | archived_validation_predictions.parquet | known grid and advertised filters; actual marked retrospective | 404 grid or no matching record | 5 min |
| GET | /api/vegetation/availability | Available accepted Sentinel-2 dates | region?, date? | observation dates and counts | vegetation/available_dates.json | date must be in observed date list | 200 [] for no matching date | 1 hour |
| GET | /api/vegetation/map | Quality-controlled index values by grid | region, date, index=NDVI/NDBI/NDWI | grid_id, index value, quality fields | vegetation/grid_observations/*.parquet | observed date/index only; no interpolation | 200 empty rows if unavailable; 400 unknown index | 1 hour |
| GET | /api/vegetation/summary | Region/acquisition/month summaries | region?, year?, month? | means/medians/counts/coverage | vegetation/regional_summary.parquet; historical summaries | filter against observed periods | 200 empty result | 1 day |
| GET | /api/historical/lst | Acquisition-balanced Landsat summaries | region?, year?, month?, season? | acquisition/period summaries | historical/lst_*_summary.* | before locked-test cutoff; no missing period fill | 200 empty rows | 1 day |
| GET | /api/historical/vegetation | Acquisition-balanced index trends | region?, index?, year?, month? | mean/median/index counts/coverage | historical/vegetation_*_summary.* | accepted observations and documented cutoff | 200 empty rows | 1 day |
| GET | /api/models | List six available methods | none | model registry records | models/model_registry.json | only IDs in registry | 200 [] if registry not ready | 10 min |
| GET | /api/models/comparison | Validation metrics for all methods | none | cohort + metrics | models/model_comparison.json | show cohort and mode; R² not accuracy | 200 JSON | 1 day |
| GET | /api/models/{model_id}/metrics | Metrics for known model | model_id | metrics, cohort, limitations | models/model_comparison.json | ID allowlist | 404 unknown ID | 1 day |
| GET | /api/models/{model_id}/feature-importance | Existing model-specific explainability | model_id | importance_type and named features | models/feature_importance.json | no cross-scale comparison or causal wording | 200 unavailable if no valid source | 1 day |
| POST | /api/inference/archived | Re-run approved archived validation record with trained model | {record_id, model_id} | {record_id, model_id, predicted_LST_Celsius, mode} | inference.py + approved validation feature parquet | record ID must exist in validation; model ID allowlisted; actual is not input; never accepts paths | 400 bad input; 404 unknown record/model; 503 model not loaded | Do not cache POST by default |

### Heat Risk v1 endpoints

Heat Risk classifications are calculated from regression-predicted Landsat LST and the frozen seasonal historical thresholds. They are relative surface heat categories, not validated human-health predictions. Every forecast selection is an exact archived validation combination; the test split is not served.

| Method | Path | Purpose | Query/body | Response and bounds |
|---|---|---|---|---|
| GET | /api/v1/heat-risk/thresholds | Frozen seasonal thresholds, cutoff and support | none | Four seasons including explicit unsupported seasons |
| GET | /api/v1/heat-risk/availability | Actual available region/model/horizon/acquisition combinations | region?, model?, horizon_hours? | Observed combinations only; no Cartesian-product inference |
| GET | /api/v1/heat-risk/map | Per-grid categories, thresholds, coverage and retrospective fields | region, model, horizon_hours, target_acquisition_time_utc, issue? | At most 400 assigned grid cells, keyed by the authoritative `grid_id`; geometry is fetched separately |
| GET | /api/v1/heat-risk/summary | Reconciled category totals, denominator definitions and LST range | same selection as map | No cell rows; percentages explicitly distinguish classified cells from all assigned cells |
| GET | /api/v1/heat-risk/grid/{grid_id} | Minimal category/LST/NDVI fields plus expandable technical detail | same selection as map | One verified grid; actuals and errors are marked retrospective |
| GET | /api/v1/heat-risk/metrics | Validation metrics by scope | scope, model?, region?, horizon?, target?, limit≤200, offset? | Overall, horizon, region, acquisition or acquisition-balanced |
| GET | /api/v1/heat-risk/confusion-matrix | Validation confusion counts | scope, model?, region?, horizon?, target? | Fixed 3×3 category cells for selected grouping |

## Common response rules

- JSON is UTF-8; timestamps are ISO-8601 UTC. Display dates may additionally use Asia/Kolkata.
- Return no-data as an empty `cells` array plus `available_grid_cells: 0`; never encode unavailable data as zero or interpolate it.
- Forecast map cells are keyed by `grid_id` and joined to static geometry separately.
- Model binaries are not static assets. The server loads models from a fixed allowlist/registry; client input cannot provide filesystem paths.
- API errors should use a stable `{error_code, message, details?}` body. Suggested codes: `invalid_filter`, `unknown_region`, `unknown_grid`, `unknown_model`, `combination_unavailable`, `record_not_found`, `data_not_ready`, `internal_error`.
- Archived inference accepts only a Phase 2 validation `record_id` and allowlisted trained model. It returns a prediction and mode; target LST is never passed to the model.

The Phase 1C prediction lab uses `GET /api/v1/models/predictions/sample` with optional `region`, `model_id`, `horizon_hours`, `target_acquisition_time_utc`, `grid_id`, and `record_id` filters. Existing clients that omit these parameters retain the original behavior. Filtered reads still use the validation prediction frame and respond with `metadata.partition=validation` and `metadata.test_used=false`. This narrow enhancement supports exact map-to-lab handoff and is regression-tested.

## Example forecast-map payload

```json
{
  "mode": "Archived validation forecast demonstration",
  "region": "Clement Town",
  "model": "ridge_regression",
  "forecast_horizon_hours": 24,
  "target_acquisition_time_utc": "2026-05-17T05:17:34.218000+00:00",
  "total_grid_cells": 400,
  "available_grid_cells": 400,
  "coverage_pct": 100.0,
  "cells": [
    {
      "grid_id": "G100_2105_33510",
      "actual_LST_Celsius": 34.061475236213,
      "predicted_LST_Celsius": 36.7784792941494,
      "signed_error_Celsius": 2.71700405793639,
      "absolute_error_Celsius": 2.71700405793639
    },
    {
      "grid_id": "G100_2105_33511",
      "actual_LST_Celsius": 34.5114917627983,
      "predicted_LST_Celsius": 36.8461992773083,
      "signed_error_Celsius": 2.33470751450998,
      "absolute_error_Celsius": 2.33470751450998
    }
  ]
}
```

Caching static geometry/catalog data is safe for a day; availability and archived map filters can use short five-minute caches. Historical summaries can use longer caches because inputs are versioned static snapshots.
