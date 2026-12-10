"""Generate future application API, frontend and demonstration specifications."""
from __future__ import annotations
import json
import pandas as pd
from src.app_data.common import *


def write_application_docs(forecast_result,vegetation_summary,grid_summary):
    default=forecast_result["summary"]["recommended_coverage_based_combination"]
    row=forecast_result["default"]
    date=pd.Timestamp(default["target_acquisition_time_utc"])
    region=default["region"]
    sample_cells=row["cells"]
    first=sample_cells[0] if sample_cells else {}
    api=[
      ("GET","/api/health","Process/data readiness","none","{status, app_data_version}","manifest and health check","No authentication data; no source target reads","200 ready or 503 data unavailable","short TTL"),
      ("GET","/api/project/summary","Verified overview statistics","none","dashboard_summary.json","static app metadata","None","200 JSON","10 min"),
      ("GET","/api/regions","Region catalog","none","region_id, name, slug, count, bounds","region_catalog.json","slug is one of six catalog regions","200 [] only if catalog missing; otherwise six","1 day"),
      ("GET","/api/regions/{region_id}","One region and nominal/projected area metadata","region_id","region metadata","region_catalog.json","known ID/slug only","404 unknown region","1 day"),
      ("GET","/api/geometry/regions","Return original study polygons","format=geojson","FeatureCollection","geometry/study_regions.geojson","6 original geometries; WGS84 GeoJSON","503 until EE geometry export; never return substitute","1 day"),
      ("GET","/api/geometry/grids","Return cell polygons, optionally bbox","region_id?, bbox?","FeatureCollection","geometry/grid_100m.geojson","region/bbox filters; preserve original full cells","503 pending export; 400 invalid bbox","1 day"),
      ("GET","/api/geometry/grids/{region_id}","Region-specific full-cell polygons","region_id","FeatureCollection","geometry/regions/{slug}.geojson","known region; no clipping","503 pending export; 404 unknown","1 day"),
      ("GET","/api/forecast/availability","Enumerate supported date/model/horizon/region combinations","region?, model?, horizon_hours?","availability rows incl coverage","forecasting/availability_matrix.json","validate catalog values; return only observed combos","200 [] for unsupported filters","5 min"),
      ("GET","/api/forecast/map","Grid values for a verified filter combination","region, target date, horizon, model","mode, available/expected cells, cells[{grid_id,value}]","archived_validation_predictions.parquet","exact advertised combo; no missing-value filling","200 empty cells with 0 coverage or 400 bad filters","5 min"),
      ("GET","/api/forecast/summary","Regional metrics/coverage for selected combination","region?, date?, horizon?, model?","coverage and summary statistics","coverage_summary.csv","metrics computed on present rows only","200 empty result for unavailable filters","5 min"),
      ("GET","/api/forecast/grid/{grid_id}","Grid forecast and retrospective validation details","grid_id, model?, horizon?, date?","feature, actual, prediction, errors, issue/target times","archived_validation_predictions.parquet","known grid and advertised filters; actual marked retrospective","404 grid or no matching record","5 min"),
      ("GET","/api/vegetation/availability","Available accepted Sentinel-2 dates","region?, date?","observation dates and counts","vegetation/available_dates.json","date must be in observed date list","200 [] for no matching date","1 hour"),
      ("GET","/api/vegetation/map","Quality-controlled index values by grid","region, date, index=NDVI|NDBI|NDWI","grid_id, index value, quality fields","vegetation/grid_observations/*.parquet","observed date/index only; no interpolation","200 empty rows if unavailable; 400 unknown index","1 hour"),
      ("GET","/api/vegetation/summary","Region/acquisition/month summaries","region?, year?, month?","means/medians/counts/coverage","vegetation/regional_summary.parquet; historical summaries","filter against observed periods","200 empty result","1 day"),
      ("GET","/api/historical/lst","Acquisition-balanced Landsat summaries","region?, year?, month?, season?","acquisition/period summaries","historical/lst_*_summary.*","before locked-test cutoff; no missing period fill","200 empty rows","1 day"),
      ("GET","/api/historical/vegetation","Acquisition-balanced index trends","region?, index?, year?, month?","mean/median/index counts/coverage","historical/vegetation_*_summary.*","accepted observations and documented cutoff","200 empty rows","1 day"),
      ("GET","/api/models","List six available methods","none","model registry records","models/model_registry.json","only IDs in registry","200 [] if registry not ready","10 min"),
      ("GET","/api/models/comparison","Validation metrics for all methods","none","cohort + metrics","models/model_comparison.json","show cohort and mode; R² not accuracy","200 JSON","1 day"),
      ("GET","/api/models/{model_id}/metrics","Metrics for known model","model_id","metrics, cohort, limitations","models/model_comparison.json","ID allowlist","404 unknown ID","1 day"),
      ("GET","/api/models/{model_id}/feature-importance","Existing model-specific explainability","model_id","importance_type and named features","models/feature_importance.json","no cross-scale comparison or causal wording","200 unavailable if no valid source","1 day"),
      ("POST","/api/inference/archived","Re-run approved archived validation record with trained model","{record_id, model_id}","{record_id, model_id, predicted_LST_Celsius, mode}","inference.py + approved validation feature parquet","record ID must exist in validation; model ID allowlisted; actual is not input; never accepts paths","400 bad input; 404 unknown record/model; 503 model not loaded","Do not cache POST by default")]
    lines=["# Proposed API contract — Application Phase 1B","","**Status: specification only; no API has been implemented.** All forecast endpoints return mode `Archived validation forecast demonstration`. Actual LST is a retrospective validation outcome, never an inference input. The test split is excluded.","",f"Current genuine example combination: `{region}`, `{date.isoformat()}`, 24 h, Ridge; {default['available_grid_cells']}/400 cells ({default['coverage_pct']:.1f}% coverage). Example grid `{first.get('grid_id','unavailable')}` with predicted LST {first.get('predicted_LST_Celsius','unavailable')} °C. Geometry delivery remains unavailable until the existing Earth Engine assets are exported.","", "## Endpoints", "", "| Method | Path | Purpose | Query/body | Response | Source | Validation | Empty/errors | Cache |", "|---|---|---|---|---|---|---|---|---|"]
    for r in api: lines.append("| " + " | ".join(str(x).replace("|","/") for x in r) + " |")
    lines += ["", "## Common response rules", "", "- JSON is UTF-8; timestamps are ISO-8601 UTC. Display dates may additionally use Asia/Kolkata.","- Return no-data as an empty `cells` array plus `available_grid_cells: 0`; never encode unavailable data as zero or interpolate it.","- Forecast map cells are keyed by `grid_id` and joined to static geometry separately.","- Model binaries are not static assets. The server loads models from a fixed allowlist/registry; client input cannot provide filesystem paths.","- API errors should use a stable `{error_code, message, details?}` body. Suggested codes: `invalid_filter`, `unknown_region`, `unknown_grid`, `unknown_model`, `combination_unavailable`, `record_not_found`, `data_not_ready`, `internal_error`.","- Archived inference accepts only a Phase 2 validation `record_id` and allowlisted trained model. It returns a prediction and mode; target LST is never passed to the model.","", "## Example forecast-map payload", "", "```json",json.dumps(clean_json_value({"mode":"Archived validation forecast demonstration","region":region,"model":"ridge_regression","forecast_horizon_hours":24,"target_acquisition_time_utc":date.isoformat(),"total_grid_cells":400,"available_grid_cells":default["available_grid_cells"],"coverage_pct":default["coverage_pct"],"cells":sample_cells[:2]}),indent=2,ensure_ascii=False),"```","", "Caching static geometry/catalog data is safe for a day; availability and archived map filters can use short five-minute caches. Historical summaries can use longer caches because inputs are versioned static snapshots."]
    write_markdown(ROOT/"docs/application/API_CONTRACT.md","\n".join(lines))
    pages='''# Frontend data requirements — Application Phase 1B

**Specification only. React/Vite/Tailwind/Leaflet/Recharts are proposed; no frontend has been implemented.** Forecast labels must always say “Archived validation forecast demonstration.” The label is clear-sky daytime Landsat LST, not air temperature or validated heat-health risk.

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
- Planned stack: React + Vite + Tailwind; React Leaflet; Recharts; Python FastAPI/Pydantic reads the manifest and local Parquet/GeoJSON. PostgreSQL/PostGIS and live forecasting remain deferred.
'''
    write_markdown(ROOT/"docs/application/FRONTEND_DATA_REQUIREMENTS.md",pages)
    scenarios=[{"scenario":"Six study regions and grid","status":"pending authenticated local geometry export","filters":{},"note":"Region asset uses source property `name`; exporter maps it to canonical `region_name`. Use original polygons; do not substitute point markers or hand-built squares as if polygons."},
      {"scenario":"Recommended Ridge 24 h map","region":region,"target_acquisition_time_utc":date.isoformat(),"horizon_hours":24,"model":"ridge_regression","coverage_cells":default["available_grid_cells"],"coverage_pct":default["coverage_pct"],"example_grid_id":first.get("grid_id")},
      {"scenario":"Horizon comparison","region":region,"target_acquisition_time_utc":date.isoformat(),"model":"ridge_regression","horizons_hours":HORIZONS,"available_combinations":forecast_result["coverage"].query("region_name == @region and model_name == 'ridge_regression'").groupby("forecast_horizon_hours").target_acquisition_time.nunique().to_dict()},
      {"scenario":"Model comparison","region":region,"target_acquisition_time_utc":date.isoformat(),"horizon_hours":24,"models":["ridge_regression","xgboost","historical_climatology"],"coverage_cells_by_model":forecast_result["coverage"].query("region_name == @region and target_acquisition_time == @date and forecast_horizon_hours == 24 and model_name in ['ridge_regression','xgboost','historical_climatology']")[["model_name","available_grid_cells"]].to_dict("records")},
      {"scenario":"Retrospective actual vs predicted","region":region,"target_acquisition_time_utc":date.isoformat(),"grid_id":first.get("grid_id"),"model":"ridge_regression","horizon_hours":24,"actual_LST_Celsius":first.get("actual_LST_Celsius"),"predicted_LST_Celsius":first.get("predicted_LST_Celsius"),"note":"Actual is available only for retrospective validation analysis."},
      {"scenario":"Grid inspection","grid_id":first.get("grid_id"),"region":region,"source":"samples/grid_inspection_sample.json"},
      {"scenario":"Quality-controlled vegetation","source":"samples/vegetation_sample.csv","cutoff_exclusive_utc":vegetation_summary["cutoff_exclusive"]},
      {"scenario":"Random Forest regularization","source":"reports/ml_phase2/phase1_vs_phase2_comparison.csv","phase1_mae_Celsius":3.7252248694514334,"phase2_mae_Celsius":2.9659203342209928,"improvement_pct":20.383,"note":"Seven validation acquisitions; preliminary."},
      {"scenario":"Explain missing-cell coverage","source":"forecasting/coverage_summary.csv","rule":"Show available count/expected count; leave unavailable cells no-data."},
      {"scenario":"Archived Ridge inference smoke demonstration","record_id":sample_cells[0].get("record_id") if sample_cells else None,"model":"ridge_regression","source":"src/ml/inference.py","note":"Accept an approved validation record ID; actual target is not passed as a model feature."}]
    atomic_json(ROOT/"docs/application/demo_scenarios.json",clean_json_value({"scenarios":scenarios}))
    walk=f'''# Demonstration scenarios and five-minute walkthrough

All forecast examples are **Archived validation forecast demonstration** examples. Choose filters from `data/app/v1/forecasting/availability_matrix.json`; actual LST is a retrospective label. No locked test dates/targets are present.

## Real coverage-based scenarios

The recommended default uses maximum observed grid coverage among `ridge_regression` (Ridge) 24-hour validation combinations, with recency as tie-break (not prediction accuracy): **{region}**, target acquisition **{date.isoformat()} UTC** ({date.tz_convert('Asia/Kolkata').strftime('%Y-%m-%d')} Asia/Kolkata), **{default['available_grid_cells']}/400 cells ({default['coverage_pct']:.1f}%)**. Example grid ID: `{first.get('grid_id','unavailable')}`.

Other real supported cases, per the generated availability matrix, include comparing Ridge/XGBoost/climatology at this date, switching horizons when that exact combination exists, opening the selected grid inspection sample, reviewing accepted Sentinel-2 observations, and showing the Random Forest Phase 1→2 validation MAE improvement (3.725→2.966°C). The full date/model/horizon/region combinations and counts are in the app CSV/JSON; do not assume absent combinations are available.

## Five-minute walkthrough

1. **0:00–0:40:** Introduce six selected Dehradun study regions, the permanent grid and the clear-sky Landsat LST target.
2. **0:40–1:20:** Show the region/grid layer if the authoritative GeoJSON export is available. Until then, explicitly show geometry as not ready.
3. **1:20–2:15:** Open the recommended Ridge 24 h archived validation map and report its measured coverage; explain gray/no-data cells.
4. **2:15–3:05:** Compare Ridge, XGBoost and historical climatology, noting climatology is still the strongest validation benchmark.
5. **3:05–3:45:** Inspect a grid record and distinguish forecast-time predictors from retrospective actual LST.
6. **3:45–4:25:** Show NDVI/NDBI/NDWI as spectral indices and explain quality coverage and their interpretive limits.
7. **4:25–5:00:** Show fold methodology, limited acquisition count, locked test, and future backend/frontend work.

See `data/app/v1/samples/` for genuine machine-readable verification samples. Geometry sample paths are not written until the assets are successfully exported.
'''
    write_markdown(ROOT/"docs/application/DEMO_SCENARIOS.md",walk)

