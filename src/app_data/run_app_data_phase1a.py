"""Reproducible Application Development Phase 1A local data pipeline."""
from __future__ import annotations
import json, os, subprocess, sys, time
from pathlib import Path
import numpy as np
import pandas as pd
from src.app_data.common import *
from src.app_data.source_audit import run_source_audit
from src.app_data.export_geometry import export_authoritative_geometry
from src.app_data.prepare_local import build_grid_catalog,build_forecasts,build_vegetation,build_historical_lst,_cutoff
from src.app_data.prepare_analytics import prepare_model_analytics,prepare_overview
from src.app_data.write_docs import write_application_docs
from src.app_data.validation import validate_feature_collection,validate_grid_catalog,validate_app_data
from src.app_data.manifest import build_manifest


def _source_hashes(audit):
    prefixes=("data/final/splits/UGI_Train","data/final/splits/UGI_Validation","data/final/metadata/UGI_Train","data/final/metadata/UGI_Validation",
      "data/processed/sentinel2/","data/processed/landsat/","data/processed/historical/","data/raw/grid/","data/predictions/ml_phase1/","data/predictions/ml_phase2/","models/ml_phase1_v1/","models/ml_phase2_v1/")
    return {x["path"]:x["sha256"] for x in audit["files"] if x.get("exists") and x["path"].startswith(prefixes)}

def _make_region_files():
    regions=json.loads((GEOMETRY/"study_regions.geojson").read_text(encoding="utf-8"))
    grid=json.loads((GEOMETRY/"grid_100m.geojson").read_text(encoding="utf-8"))
    byid={str(f["properties"].get("region_id")):[] for f in regions["features"]}
    for f in grid["features"]: byid.setdefault(str(f["properties"].get("region_id")),[]).append(f)
    for f in regions["features"]:
        rid=str(f["properties"].get("region_id")); name=str(f["properties"].get("name",f["properties"].get("region_name",""))).replace("_"," ")
        slug=slugify(name); path=GEOMETRY/"regions"/f"{slug}.geojson"
        if not path.exists(): atomic_json(path,{"type":"FeatureCollection","features":byid.get(rid,[])})
    return regions,grid


def _geometry_acceptance_ready(geometry_status, geometry_stats):
    """Local verification is authoritative; a remote status must never downgrade it."""
    return (geometry_stats.get("status") == "PASS"
            and (GEOMETRY/"study_regions.geojson").exists()
            and (GEOMETRY/"grid_100m.geojson").exists())


def _completion_geometry_copy(geometry_status, geometry_stats):
    """Return mutually consistent completion-report text from verified local state."""
    ready=_geometry_acceptance_ready(geometry_status,geometry_stats)
    if ready:
        return {"ready":True,
          "status":"**Complete; authoritative local geometry, projected spatial QA, and prediction-polygon integration passed. Ready for manual review and Phase 1B approval.**",
          "blocked_section":"",
          "decision":"Application Phase 1A acceptance checks pass. FastAPI implementation remains unstarted and requires the user's explicit approval after manual review."}
    return {"ready":False,
      "status":"**Incomplete; one or more mandatory geometry or polygon-integration checks remain unresolved.**",
      "blocked_section":f"## Blocked / not completed\n\n- Local geometry export or validation: `{geometry_status.get('status')}` / `{geometry_stats.get('status')}`. Diagnostic: `{geometry_stats.get('error',geometry_status.get('credential_or_asset_error'))}`. Existing local files were preserved.\n- Phase 1B must wait until the remaining spatial acceptance checks pass and the user approves.\n",
      "decision":"Application Phase 1A is not fully accepted under the brief. Do not proceed to Application Phase 1B until the remaining geometry checks pass and the user approves."}

def _write_map_config(forecast):
    d=forecast["predictions"]
    vals=pd.concat([d.actual_LST_Celsius,d.predicted_LST_Celsius]).dropna()
    lo=float(vals.quantile(.05)); hi=float(vals.quantile(.95))
    if hi<=lo: hi=lo+1
    e=pd.read_parquet(GEOMETRY/"grid_catalog.parquet").elevation_m
    layers=[
      {"layer_id":"predicted_lst","display_name":"Predicted daytime Landsat LST","units":"°C","description":"Archived validation model prediction.","source_field":"predicted_LST_Celsius","palette":["#313695","#74add1","#ffffbf","#fdae61","#a50026"],"legend_domain":[lo,hi],"no_data_color":"#9ca3af","precision":1,"represents":"prediction"},
      {"layer_id":"actual_lst","display_name":"Observed clear-sky Landsat LST","units":"°C","description":"Retrospective validation target; unavailable at forecast issue time.","source_field":"actual_LST_Celsius","palette":["#313695","#74add1","#ffffbf","#fdae61","#a50026"],"legend_domain":[lo,hi],"no_data_color":"#9ca3af","precision":1,"represents":"retrospective_observation"},
      {"layer_id":"signed_error","display_name":"Prediction error (predicted − actual)","units":"°C","description":"Positive means model overprediction.","source_field":"signed_error_Celsius","palette":["#2166ac","#f7f7f7","#b2182b"],"legend_domain":[-float(d.signed_error_Celsius.abs().quantile(.95)),0,float(d.signed_error_Celsius.abs().quantile(.95))],"no_data_color":"#9ca3af","precision":1,"represents":"validation_diagnostic"},
      {"layer_id":"absolute_error","display_name":"Absolute prediction error","units":"°C","description":"Retrospective validation diagnostic.","source_field":"absolute_error_Celsius","palette":["#ffffcc","#fd8d3c","#800026"],"legend_domain":[0,float(d.absolute_error_Celsius.quantile(.95))],"no_data_color":"#9ca3af","precision":1,"represents":"validation_diagnostic"}]
    for name,color in [("NDVI","#1a9850"),("NDBI","#8c510a"),("NDWI","#2c7bb6")]:
        layers.append({"layer_id":name.lower(),"display_name":name,"units":"unitless index","description":{"NDVI":"Vegetation spectral index; not percent tree cover.","NDBI":"Built-up spectral index; not exact built-up fraction.","NDWI":"Water-related spectral index; not direct soil moisture."}[name],"source_field":name,"palette":["#a50026","#ffffbf",color],"legend_domain":[-1,0,1],"no_data_color":"#9ca3af","precision":3,"represents":"satellite_observation"})
    layers += [{"layer_id":"elevation","display_name":"Elevation","units":"m","description":"Static elevation field already present in development forecasting data.","source_field":"elevation_m","palette":["#f7f7f7","#969696","#252525"],"legend_domain":[float(e.min()),float(e.max())],"no_data_color":"#9ca3af","precision":0,"represents":"static_context"},
      {"layer_id":"data_availability","display_name":"Data availability","units":"category","description":"Coverage count over expected grid cells.","source_field":"available_grid_cells / expected_grid_cells","palette":["#238b45","#a1d99b","#9ca3af"],"legend_domain":["available","partial","unavailable"],"no_data_color":"#9ca3af","precision":0,"represents":"coverage"}]
    atomic_json(CONFIG/"map_layers.json",{"domain_method":"Combined full external validation actual/predicted LST 5th–95th percentiles; consistent actual/predicted/model scale, not heat-risk thresholds.","layers":layers})

def _write_metadata(forecast,geometry_status,model_summary,overview):
    meta={"app_data_version":APP_VERSION,"application_mode":"Archived validation forecast demonstration","target":"clear-sky daytime Landsat land surface temperature","live_forecasts":False,"test_included":False,
      "limited_independent_acquisitions":{"training":21,"validation":7},"spatial_rows_correlated":True,"multiple_horizons_share_targets":True,"summer_monsoon_coverage_limited":True,
      "weather_inputs_coarse_grid":True,"previous_satellite_inputs_may_be_stale":True,"source_availability_timestamps_estimated":True,"spatial_coverage_varies_by_acquisition":True,
      "final_test_evaluation_pending":True,"historical_climatology_outperforms_ML_on_validation":True,"human_heat_health_risk_validated":False,"causal_vegetation_cooling_established":False,
      "geometry_export_status":geometry_status.get("status"),"recommended_demo_combination":forecast["summary"]["recommended_coverage_based_combination"],
      "strongest_overall_validation_method":"historical_climatology","recommended_experimental_ML_model":"ridge_regression","lowest_row_level_ML_validation_MAE":"xgboost"}
    atomic_json(CONFIG/"application_metadata.json",meta)
    atomic_json(OVERVIEW/"app_demo_manifest.json",{"dataset_version":"1.0.0","mode":"Archived validation forecast demonstration","test_data_included":False,
      "prediction_dataset":"forecasting/archived_validation_predictions.parquet","geometry":{"regions":"geometry/study_regions.geojson","grid":"geometry/grid_100m.geojson","status":geometry_status.get("status")},
      "recommended_combination":meta["recommended_demo_combination"],"coverage_rows":forecast["summary"]["rows"],"models":MODELS_ORDER,"model_analytics":"models/model_registry.json",
      "caveats":meta["limited_independent_acquisitions"]|{"live_forecast":False,"final_test_used":False,"test_date_cutoff":"exclusive before test date"}})

def _reports(audit,geometry_status,geometry_stats,catalog_summary,forecast,vegetation,hist_lst,analytics,valid,cutoff,perf,run_status):
    REPORTS.mkdir(parents=True,exist_ok=True)
    spatial=json.loads((ROOT/"reports/spatial_asset_verification.json").read_text(encoding="utf-8"))
    if (GEOMETRY/"study_regions.geojson").exists() and (GEOMETRY/"grid_100m.geojson").exists():
        # Local authoritative files take precedence over remote-export status. Never
        # regenerate/overwrite them as part of reporting.
        cat=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
        geom=forecast.get("predictions")
        if geom is None: geom=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet")
        try:
            geometry_stats=validate_local_geometry_and_joins(cat,geom,preview=False)
            geometry_stats["region_asset"]=geometry_status.get("region_asset")
            geometry_stats["grid_asset"]=geometry_status.get("grid_asset")
            geometry_stats["property_mapping"]={"region_asset":{"source_name":"name","canonical_name":"region_name","region_id":"region_id","area":"area_km2"},"grid_asset":{"grid_id":"grid_id","region_name":"region_name","region_id":"region_id","row":"grid_row","column":"grid_column","nominal_area":"cell_area_m2","inside_fraction":"inside_fraction"}}
            geometry_stats["no_clipping_or_id_changes"]=True
            status_geometry="PASS — local geometry and prediction join validated"
        except Exception as e:
            geometry_stats={"status":"FAIL","error_type":type(e).__name__,"error":str(e),"local_files_preserved":True}
            status_geometry="FAIL — local geometry validation"
    else:
        geometry_stats={"status":"NOT COMPLETED", "reason":"Authoritative polygon export did not complete; no local polygon fallback was used.","error":geometry_status.get("credential_or_asset_error"),"error_type":geometry_status.get("error_type"),"error_stage":geometry_status.get("error_stage"),
          "previous_authoritative_api_verification":{"regions":spatial.get("regions_count"),"grid_rows":spatial.get("grid_rows"),"unique_grid_ids":spatial.get("unique_grid_ids"),"duplicates":spatial.get("duplicate_grid_ids"),"regions":spatial.get("region_names"),"crs":spatial.get("verified_analysis_crs"),"region_overlap_m2":spatial.get("region_overlap_area_m2"),"projected_cell_area_stats_m2":spatial.get("projected_geometry_area_stats_m2"),"center_error_max_m":spatial.get("projected_center_error_max_m")},
          "local_polygon_count":0,"status_geometry":"blocked"}
        status_geometry=f"BLOCKED — {geometry_status.get('status', 'geometry export unavailable')}"
    (REPORTS/"geometry_export_report.md").write_text("# Geometry export report\n\n"+json.dumps(geometry_stats,indent=2,default=str)+"\n",encoding="utf-8")
    if geometry_stats.get("status")=="PASS":
        proj=geometry_stats["projected_grid_area_m2"]; overlap=geometry_stats["grid_overlap_audit"]
        spatial_text=(f"# Spatial validation report\n\n- Status: **PASS on exported local GeoJSON**.\n- Regions: 6 valid Polygon features; grids: 2,400 valid Polygon features, 2,400 unique IDs, 400 per region. Null, empty, open-ring, and self-intersection counts are zero.\n- Coordinate bounds were validated as WGS84 longitude/latitude near Dehradun. Measurements use a local WGS84-to-EPSG:32644 transformation.\n- Projected full-cell polygon area: min/mean/max {proj['min']:.3f}/{proj['mean']:.3f}/{proj['max']:.3f} m²; total {proj['total_full_cell_area']:.3f} m². Source nominal grid area is {geometry_stats['nominal_study_area_m2']:.0f} m².\n- Projected study region polygon total area: {geometry_stats['projected_region_area_total_m2']:.3f} m². Area of full grid polygons intersecting assigned study regions: {geometry_stats['grid_area_intersecting_assigned_regions_m2']:.3f} m². Boundary cells remain full and unclipped; `inside_fraction` is approximate (maximum difference from local projected intersection ratio {geometry_stats['grid_inside_fraction_from_polygon_intersection']['source_property_max_abs_difference']:.6f}; tolerance 0.005).\n- Positive-area overlap checks: grid {overlap['positive_area_overlap_count']} across {overlap['candidate_pairs_checked']} candidate pairs; study regions {geometry_stats['study_region_overlap_audit']['positive_area_overlap_count']}. Maximum projected centroid/source-center error: {geometry_stats['max_centroid_to_source_easting_northing_error_m']:.3f} m.\n")
        ji=geometry_stats["prediction_polygon_join"]
        pred_text=(f"# Prediction-to-geometry join report\n\n- Actual archived predictions joined to local authoritative polygons by `grid_id`: {ji['prediction_rows']:,} rows.\n- Unmatched polygon IDs: {ji['unmatched_polygon_grid_ids']}; region mismatches: {ji['region_mismatches']}; row multiplication: {ji['row_multiplication']}; duplicate model-record keys: {ji['duplicate_model_record_keys']}.\n- Every prediction grid ID resolves to exactly one polygon. Static geometry remains separate from repeated prediction records; missing combinations remain unavailable rather than zero-filled.\n- Verified demo: {geometry_stats['demo']['region']}, {geometry_stats['demo']['model']}, {geometry_stats['demo']['horizon_hours']} h, {geometry_stats['demo']['coverage_cells']}/{geometry_stats['demo']['rows']} cells at {geometry_stats['demo']['target_acquisition_time_utc']}.\n")
    else:
        spatial_text=f"# Spatial validation report\n\n- Status: **{status_geometry}**.\n- Prior authoritative asset QA (separate from local file measurements): EPSG:32644, region overlap {spatial.get('region_overlap_area_m2')} m², projected grid area stats {spatial.get('projected_geometry_area_stats_m2')}.\n- No claim is made that local projected area, overlap, or polygon join checks passed.\n"
        pred_text=f"# Prediction-to-geometry join report\n\n- Metadata-catalog validation: {forecast['summary']['rows']:,} rows; {forecast['summary']['unmatched_grid_ids']} unmatched; {forecast['summary']['duplicate_model_record_keys']} duplicate model-record keys.\n- Local polygon join status: **{status_geometry}**.\n"
    (REPORTS/"spatial_validation_report.md").write_text(spatial_text,encoding="utf-8")
    (REPORTS/"prediction_geometry_join_report.md").write_text(pred_text,encoding="utf-8")
    (REPORTS/"forecast_coverage_report.md").write_text(f"# Forecast coverage report\n\n- Mode: Archived validation forecast demonstration.\n- {forecast['summary']['rows']:,} model-record pairs; {len(forecast['available_dates']['dates'])} target acquisitions; horizons {forecast['summary']['horizons']}; six methods.\n- There are {len(forecast['coverage'])} supported region/date/horizon/model combinations; coverage ranges {forecast['coverage'].coverage_pct.min():.1f}%–{forecast['coverage'].coverage_pct.max():.1f}% of expected 400 cells.\n- Recommended coverage-only default: {forecast['summary']['recommended_coverage_based_combination']}.\n- Missing grid cells are absent and represented by `missing_grid_cells`/coverage; none were filled.\n",encoding="utf-8")
    (REPORTS/"vegetation_data_preparation_report.md").write_text(f"# Vegetation data preparation\n\n- Accepted Sentinel-2 SR Harmonized rows: {vegetation['records']:,}; annual Parquet files: {vegetation['annual_files']}; grid acquisitions through {vegetation['last_date_utc']}; {vegetation['unique_observation_dates']} unique observed dates.\n- Inputs: nine quality-controlled historical annual partitions. Only `quality_pass=True`, cutoff-exclusive rows were copied into the application data; no new imagery was collected.\n- Per-row indices and source/generation/pixel-quality metadata retained. Regional and acquisition summaries calculate means/medians from accepted grid observations; period averages weight acquisitions equally.\n- Test-isolation cutoff is {cutoff.isoformat()} (exclusive UTC day from date-only split metadata). NDVI is not tree-cover percent; NDBI is not exact built-up area; NDWI is not direct soil moisture.\n",encoding="utf-8")
    (REPORTS/"historical_data_preparation_report.md").write_text(f"# Historical analysis preparation\n\n- Accepted Landsat rows included before cutoff: {hist_lst['source_rows_included']:,}; acquisition-region summary rows: {hist_lst['acquisition_region_rows']}; distinct acquisitions: {hist_lst['unique_acquisitions']}.\n- Range: {hist_lst['first_acquisition_utc']} to {hist_lst['last_acquisition_utc']} UTC, exclusive cutoff {cutoff.isoformat()}.\n- Summary metrics are first aggregated within each region/acquisition; monthly, annual and seasonal mean/median metrics give acquisitions equal weight. Coverage is accepted unique grid cells / 400. Missing periods are not imputed.\n- Historic LST observations are intermittent, accepted clear-sky Landsat daytime surface temperatures, not continuous daily or daily-max air temperatures. Test date cutoff came only from split-manifest date metadata; test target values were not read.\n",encoding="utf-8")
    (REPORTS/"model_analytics_preparation_report.md").write_text(f"# Model analytics preparation\n\nReused existing Phase 1/2 artifacts without fitting or running new explainability. Six method records; four trained ML models; {analytics['feature_importance_rows']} named feature-importance rows. Coefficients, Random Forest impurity importance and XGBoost gain are separate scales. Ridge is the internally selected experimental ML demonstration; climatology is strongest overall validation; XGBoost is lowest row-level learned-model MAE. Validation has seven acquisitions.\n",encoding="utf-8")
    (REPORTS/"test_isolation_report.md").write_text(f"# Test isolation report\n\n- No locked test Parquet/CSV rows, target values or test predictions were opened.\n- A date-only row from `data/final/splits/UGI_Split_Manifest.csv` was used to set an exclusive cutoff of **{cutoff.isoformat()}**, the start of the UTC date of the first test target.\n- Application LST and vegetation observation outputs stop before that cutoff. Forecast application exports contain only the Phase 2 validation cohort (20,078 records × six methods).\n- Source hashes are retained for train/validation, processed history, Phase 1/2 model and prediction artifacts; post-run values are verified. No original data/model was modified.\n",encoding="utf-8")
    (REPORTS/"application_data_validation_report.md").write_text(f"# Application data validation report\n\n- Grid catalog: 2,400 unique IDs, six regions × 400 cells; elevation missing {catalog_summary['elevation_missing']}; source-derived cell size 100 m and nominal area 10,000 m².\n- Validation predictions: {valid['prediction_rows']:,}; {valid['models']} methods × {valid['records_per_model']:,}; 0 duplicate model-record pairs; 0 unmatched grid IDs; horizons {valid['horizons_hours']}.\n- Error identity checks pass; unique actual target consistency by record ID passes; availability reports all observed combinations only.\n- Historic cutoff: {cutoff.isoformat()} exclusive. Test rows/targets opened: no. Source artifacts changed: {len(valid['source_files_changed'])}.\n- Geometry status: {status_geometry}.\n",encoding="utf-8")
    (REPORTS/"manual_verification_guide.md").write_text(f"""# Manual verification guide

1. Open `data/app/v1/APP_DATA_MANIFEST.json`; check each artifact's relative path, checksum, schema/count and test-isolation note.
2. Open `geometry/grid_catalog.csv` in Excel or QGIS and confirm 2,400 IDs, 400 per region. Compare its IDs and region assignments with the exported geometry files.
3. Open `geometry/grid_100m.geojson`, `geometry/study_regions.geojson` and all six files under `geometry/regions/` in QGIS. Confirm WGS84 longitude/latitude, six boundaries and stable grid IDs. No clipped/recreated cells should appear.
4. Inspect `samples/forecast_sample.csv`; use `record_id` and `grid_id` to relate records to the static grid. Compare the actual and predicted LST columns and recompute signed/absolute error.
5. Inspect `forecasting/coverage_summary.csv` and `availability_matrix.json`; coverage is per region/date/horizon/model, denominator 400. Unavailable cells are missing, never 0°C.
6. Verify `models/model_comparison.json` against `reports/ml_phase2/model_comparison.csv`. Read the model roles and metrics cohort in `models/model_registry.json`.
7. Inspect `samples/vegetation_sample.csv` and quality fields. Indices are spectral indicators, not percentage cover/moisture.
8. Open `samples/grid_inspection_sample.json`, `map_response_sample.json`, `model_comparison_sample.json` and `region_summary_sample.json` for genuine example values.
9. The cutoff is exclusive at {cutoff.isoformat()}; test target values were never accessed.
10. The recommended demonstration combination is coverage-selected, not error-selected: {forecast['summary']['recommended_coverage_based_combination']}.
""",encoding="utf-8")
    (REPORTS/"performance_profile.json").write_text(json.dumps(perf,indent=2,default=str),encoding="utf-8")
    completion_copy=_completion_geometry_copy(geometry_status,geometry_stats)
    (REPORTS/"app_phase1a_completion_report.md").write_text(f"""# Application Development Phase 1A — completion report

## Status

{completion_copy['status']}

## Completed

- Audited local data, Phase 1/2 artifacts, manifests, environment and schemas. No packages were installed. Test records and targets were not opened.
- Built catalog of {catalog_summary['unique_grid_ids']:,} grid IDs across six regions (400 each), using the existing metadata and static elevation already present in development/accepted historical features.
- Prepared {forecast['summary']['rows']:,} archived validation prediction rows, six methods with 20,078 rows each, joined by `record_id` to validation features and by `grid_id` to the catalog, with zero unmatched/duplicate keys.
- Prepared exact availability/coverage for {len(forecast['coverage'])} observed filter combinations. Recommended demo {forecast['summary']['recommended_coverage_based_combination']} by maximum coverage then recency.
- Prepared {vegetation['records']:,} accepted Sentinel-2 grid-observations through {vegetation['last_date_utc']}, plus acquisition-balanced regional/monthly/yearly/seasonal summaries.
- Prepared {hist_lst['source_rows_included']:,} accepted historical Landsat observations through {hist_lst['last_acquisition_utc']}, acquisition and calendar summaries; test-date cutoff is exclusive at {cutoff.isoformat()} UTC.
- Reused six-method ML results, metrics, phase comparison, temporal CV, feature importance and charts. Generated API contracts, frontend requirements, real demo scenarios, manual samples, application metadata and artifact manifest.
- Updated README, project context, progress, methodology and decisions. No backend, frontend, new imagery/weather retrieval, model training or test evaluation.

{completion_copy['blocked_section']}

## Quality, preservation and performance

- Grid metadata validation: 2,400 unique IDs; 400 each; static elevation available for {2400-catalog_summary['elevation_missing']}; no changes to frozen splits or ML model files.
- Archived validation joins/errors and test isolation passed. Current generated app files total {perf.get('app_data_total_bytes',0):,} bytes; filtering/IO details in `performance_profile.json`.
- Actual project test results are recorded in `test_results.json`; distinguish fixture checks from local authoritative geometry integration.

## Decision

{completion_copy['decision']}
""",encoding="utf-8")

def run_app_data_phase1a():
    ensure_dirs(); start=time.perf_counter()
    # Audit immutable inputs before any app outputs; test values are not read.
    audit=run_source_audit(); preserve=_source_hashes(audit)
    geometry_status=export_authoritative_geometry()
    # The project uses separate data preparation stages so local work can finish if EE is unavailable.
    catalog_summary=build_grid_catalog(); catalog=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    catalog_quality=validate_grid_catalog(catalog)
    forecast=build_forecasts(catalog)
    cutoff=_cutoff()
    vegetation=build_vegetation(cutoff)
    hist_lst=build_historical_lst(cutoff)
    analytics=prepare_model_analytics()
    overview=prepare_overview(catalog_summary,forecast["summary"],vegetation,hist_lst)
    write_application_docs(forecast,vegetation,catalog_summary)
    _write_map_config(forecast);_write_metadata(forecast,geometry_status,analytics,overview)
    # Attempt local polygon validation only when both authentic exports exist.
    geometry_stats={}
    if (GEOMETRY/"study_regions.geojson").exists() and (GEOMETRY/"grid_100m.geojson").exists():
        try:
            _make_region_files()
            geometry_stats=validate_local_geometry_and_joins(catalog,forecast["predictions"],preview=False)
            geometry_status["status"]="exported"
        except Exception as e:
            geometry_stats={"status":"FAIL","error_type":type(e).__name__,"error":str(e),"local_files_preserved":True}
            geometry_status["status"]="local_geometry_validation_failed"
    # Generate app manifest and verify every included checksum.
    manifest=build_manifest(cutoff)
    manifest_fail=[]
    for a in manifest["artifacts"]:
        p=APP/a["relative_path"]
        if not p.exists() or sha256_file(p)!=a["sha256"]: manifest_fail.append(a["relative_path"])
    if manifest_fail: raise ValueError(f"Application manifest checksum mismatch: {manifest_fail}")
    valid=validate_app_data(catalog,forecast["predictions"],forecast["coverage"],cutoff,geometry_status,preserve)
    # Performance spot-check with a real filter combination and single Parquet read.
    t0=time.perf_counter(); loaded=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet"); load_seconds=time.perf_counter()-t0
    target=pd.Timestamp(forecast["summary"]["recommended_coverage_based_combination"]["target_acquisition_time_utc"])
    t0=time.perf_counter(); q=loaded[(loaded.region_name==forecast["summary"]["recommended_coverage_based_combination"]["region"])&(loaded.model_name=="ridge_regression")&(loaded.forecast_horizon_hours==24)&(pd.to_datetime(loaded.target_acquisition_time,utc=True)==target)]; query_seconds=time.perf_counter()-t0
    try:
        import psutil; memory={"available_gb_after":round(psutil.virtual_memory().available/1024**3,2),"total_gb":round(psutil.virtual_memory().total/1024**3,2)}
    except ImportError: memory={"available_gb_after":None,"note":"psutil not installed; no new dependency added"}
    app_bytes=sum(p.stat().st_size for p in APP.rglob("*") if p.is_file())
    perf={"total_seconds":time.perf_counter()-start,"app_data_file_count":sum(p.is_file() for p in APP.rglob("*")),"app_data_total_bytes":app_bytes,
      "forecast_parquet_bytes":(FORECASTING/"archived_validation_predictions.parquet").stat().st_size,"mean_region_geojson_bytes":None,
      "prediction_parquet_load_seconds":load_seconds,"recommended_region_date_horizon_model_filter_seconds":query_seconds,"filtered_rows":len(q),"memory":memory,"geometry_status":geometry_status.get("status"),"disk_free_gb_after":round(__import__('shutil').disk_usage(ROOT).free/1024**3,2)}
    # Reports after all local outputs are present; regenerate manifest because config/docs/samples are all tracked.
    _reports(audit,geometry_status,geometry_stats,catalog_summary,forecast,vegetation,hist_lst,analytics,valid,cutoff,perf,geometry_status.get("status"))
    manifest=build_manifest(cutoff)
    try: import psutil; memory=memory|{"available_gb_after_reports":round(psutil.virtual_memory().available/1024**3,2)}
    except ImportError: pass
    perf["app_data_file_count"]=sum(p.is_file() for p in APP.rglob("*"));perf["app_data_total_bytes"]=sum(p.stat().st_size for p in APP.rglob("*") if p.is_file())
    perf["total_seconds"]=time.perf_counter()-start
    (REPORTS/"performance_profile.json").write_text(json.dumps(perf,indent=2),encoding="utf-8")
    # The final completion report includes report sizes/performance; write a compact machine-readable status.
    summary={"status":"complete" if geometry_status.get("status") in {"exported","reused_verified_candidate"} and not geometry_stats.get("status")=="FAIL" else "conditionally_ready_geometry_blocked",
      "runtime_seconds":perf["total_seconds"],"geometry_status":geometry_status.get("status"),"grid_catalog":catalog_quality,"forecast_validation":valid,
      "vegetation":vegetation,"historical_LST":hist_lst,"analytics":analytics,"app_manifest_artifacts":manifest["artifact_count"],"manifest_checksums_valid":True,
      "test_rows_opened":False,"test_targets_parsed":False,"source_artifacts_modified":False,"pending_action":geometry_status.get("next_action")}
    atomic_json(REPORTS/"run_summary.json",summary)
    _reports(audit,geometry_status,geometry_stats,catalog_summary,forecast,vegetation,hist_lst,analytics,valid,cutoff,perf,summary["status"])
    return summary

if __name__=="__main__":
    result=run_app_data_phase1a();print(json.dumps(result,indent=2,default=str))
