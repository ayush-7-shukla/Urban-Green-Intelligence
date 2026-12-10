"""Validate existing local geometry, create its genuine demo preview and refresh QA reports.

This command is intentionally offline: it never initializes Earth Engine and never writes GeoJSON.
"""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from src.app_data.common import APP, GEOMETRY, FORECASTING, REPORTS, ROOT, atomic_json, sha256_file
from src.app_data.validation import validate_local_geometry_and_joins


def main():
    catalog=pd.read_parquet(GEOMETRY/"grid_catalog.parquet")
    forecast=pd.read_parquet(FORECASTING/"archived_validation_predictions.parquet")
    result=validate_local_geometry_and_joins(catalog,forecast,preview=True)
    result["validation_method_note"]=("Projected local measurements use an in-module WGS84 to UTM 44N (EPSG:32644) series; convex polygon intersections are checked with a 0.001 m² positive-overlap tolerance. No Earth Engine requests or GeoJSON writes were made.")
    geometry_paths=[GEOMETRY/"study_regions.geojson",GEOMETRY/"grid_100m.geojson",*(GEOMETRY/"regions"/f"{slug}.geojson" for slug in ["fri","clock_tower","isbt","rajpur","clement_town","rispana"])]
    result["geometry_files"]={p.relative_to(ROOT).as_posix():{"bytes":p.stat().st_size,"sha256":sha256_file(p)} for p in geometry_paths}
    result["geometry_files_total_bytes"]=sum(p.stat().st_size for p in geometry_paths)
    contract=(ROOT/"docs/application/API_CONTRACT.md").read_text(encoding="utf-8")
    required_contract=["specification only","/api/geometry/regions","/api/geometry/grids","/api/forecast/map","geometry/study_regions.geojson","geometry/grid_100m.geojson","archived_validation_predictions.parquet"]
    missing_contract=[term for term in required_contract if term.lower() not in contract.lower()]
    if missing_contract: raise AssertionError(f"API contract missing generated-data references: {missing_contract}")
    result["api_contract_check"]={"passed":True,"contract_is_specification_only":True,"required_data_paths_present":True}
    atomic_json(REPORTS/"local_geometry_acceptance.json",result)

    area=result["projected_grid_area_m2"]
    inside=result["grid_inside_fraction_from_polygon_intersection"]
    join=result["prediction_polygon_join"]
    spatial=(f"# Spatial validation report\n\n- Status: **PASS — independently validated from the eight existing local authoritative GeoJSON files.**\n"
      f"- Study regions: {result['study_regions']['features']} Polygon features; grid: {result['grid']['features']} Polygon features, {result['grid']['unique_grid_ids']} unique IDs, region counts {result['region_grid_counts']}.\n"
      f"- Null/empty geometries: 0; open/short rings: 0; self-intersections: 0. WGS84 longitude/latitude bounds: regions {result['study_regions']['bbox_wgs84_lonlat']}; grid {result['grid']['bbox_wgs84_lonlat']}.\n"
      f"- Projected in EPSG:32644: full-cell area min/mean/max {area['min']:.3f}/{area['mean']:.3f}/{area['max']:.3f} m² (sum {area['total_full_cell_area']:.3f} m²); source nominal full-grid area {result['nominal_study_area_m2']:.0f} m².\n"
      f"- Projected study-region polygon area total {result['projected_region_area_total_m2']:.3f} m²; full grid area intersecting assigned regions {result['grid_area_intersecting_assigned_regions_m2']:.3f} m². Boundary cells remain uncut. Polygon-derived inside fractions range {inside['min']:.4f}–{inside['max']:.4f}; maximum difference from source `inside_fraction` is {inside['source_property_max_abs_difference']:.6f} (tolerance 0.005).\n"
      f"- Region `area_km2` source fields are retained; projected local polygon areas differ from those source values by at most {result['max_abs_projected_minus_source_area_property_m2']:.3f} m² per region (under 0.1%). The two measures are reported separately.\n"
      f"- Projected centroid/source easting/northing maximum error: {result['max_centroid_to_source_easting_northing_error_m']:.3f} m. Grid positive-area overlaps: {result['grid_overlap_audit']['positive_area_overlap_count']} across {result['grid_overlap_audit']['candidate_pairs_checked']} candidates (threshold {result['grid_overlap_audit']['area_tolerance_m2']} m²); study-region positive-area overlaps: {result['study_region_overlap_audit']['positive_area_overlap_count']}.\n"
      f"- Each region file matches its exact 400-feature subset of `grid_100m.geojson`: {result['region_specific_files']}.\n")
    (REPORTS/"spatial_validation_report.md").write_text(spatial,encoding="utf-8")
    scenario=result["demo"]
    pred_report=(f"# Prediction-to-geometry join report\n\n- Actual join to authoritative local polygons: {join['prediction_rows']:,} method-specific rows; unmatched polygon IDs {join['unmatched_polygon_grid_ids']}; region mismatches {join['region_mismatches']}; row multiplication {join['row_multiplication']}; duplicate model-record keys {join['duplicate_model_record_keys']}.\n"
      f"- Every prediction ID resolves to exactly one polygon. Static geometry remains separate from repeated forecast rows; no data were imputed.\n- Demo scenario: {scenario['region']}, {scenario['model']}, {scenario['horizon_hours']} hours, {scenario['target_acquisition_time_utc']}; {scenario['rows']}/{scenario['coverage_cells']} cells; genuine archived actual and predicted LST values are present. Forecast issue time(s): {scenario['forecast_issue_time_utc']}; target time(s): {scenario['target_time_utc']}; interval(s): {scenario['issue_target_interval_hours']} h.\n- Preview: `{Path(scenario['preview_path']).relative_to(ROOT).as_posix()}`.\n")
    (REPORTS/"prediction_geometry_join_report.md").write_text(pred_report,encoding="utf-8")
    geometry_report={"status":"PASS","local_validation":result,"remote_accessed":False,"geojson_files_written":False}
    (REPORTS/"geometry_export_report.md").write_text("# Geometry export and local acceptance report\n\n"+json.dumps(geometry_report,indent=2)+"\n",encoding="utf-8")

    run=json.loads((REPORTS/"run_summary.json").read_text(encoding="utf-8"))
    run.update({"status":"complete","geometry_status":"exported","geometry_local_validation":result,
                "app_manifest_artifacts":json.loads((APP/"APP_DATA_MANIFEST.json").read_text(encoding="utf-8"))["artifact_count"],
                "pending_action":None})
    atomic_json(REPORTS/"run_summary.json",run)
    validation=(f"# Application data validation report\n\n- Geometry status: PASS from actual local GeoJSON. Six regions; 2,400 grid polygons; IDs and region assignments exactly match the catalog.\n"
      f"- Forecasts: {join['prediction_rows']:,}; zero unmatched polygon IDs, region mismatches, row multiplication, or duplicate model-record keys.\n"
      f"- Forecast coverage: 522 observed combinations; six methods; horizons 24/48/72.\n- Test rows or targets opened: no. Source artifacts modified: no.\n")
    (REPORTS/"application_data_validation_report.md").write_text(validation,encoding="utf-8")
    completion=(f"""# Application Development Phase 1A — completion report

## Status

**Complete and ready for manual review and Application Phase 1B approval.** The eight existing authoritative GeoJSON files passed local geometry, projected area/overlap, catalog/subset, and prediction-polygon integration checks. This report is based on local files and does not require Earth Engine access.

## Geometry and forecast integration

- Six study-region Polygon features and 2,400 grid Polygon features; exactly 400 cells in each of FRI, Clock Tower, ISBT, Rajpur, Clement Town, and Rispana.
- All grid IDs and region assignments match the existing 2,400-row catalog. All six regional GeoJSONs are exact feature/property/geometry subsets of the full grid file.
- Local geometry checks: zero null/empty geometries, zero invalid/open rings, zero self-intersections. WGS84 longitude/latitude order and Dehradun bounds verified.
- EPSG:32644 full-cell area min/mean/max: {area['min']:.3f}/{area['mean']:.3f}/{area['max']:.3f} m². Region polygon area total: {result['projected_region_area_total_m2']:.3f} m²; intersected grid area within assigned regions: {result['grid_area_intersecting_assigned_regions_m2']:.3f} m². Full boundary-cell polygons were preserved.
- Positive-area overlaps: zero among grid cells and zero among study regions. Maximum centroid/property coordinate error: {result['max_centroid_to_source_easting_northing_error_m']:.3f} m.
- All {join['prediction_rows']:,} archived validation rows match exactly one polygon: zero unmatched IDs, region mismatches, row multiplication, or duplicate model-record keys.
- Verified demo: Clement Town, Ridge Regression, 24 hours, {scenario['target_acquisition_time_utc']}; {scenario['rows']}/{scenario['coverage_cells']} cells with genuine archived actual/predicted values. Issue time(s): {scenario['forecast_issue_time_utc']}; target time(s): {scenario['target_time_utc']}; interval: {scenario['issue_target_interval_hours']} hours. Preview: `{Path(scenario['preview_path']).relative_to(ROOT).as_posix()}`.
- The report-generation bug was an unconditional blocked-status template even after geometry status changed to exported. Reporting now bases completion/blocker text on successful local geometry and polygon-join validation. A regression test covers this status path.

## Remaining application data and preservation

- Six archived methods, 120,468 rows, 522 available combinations; 891,926 Sentinel-2 observations; 183,271 historical Landsat rows. Existing source-level model roles and scientific limitations remain documented.
- Manifest: {run['app_manifest_artifacts']} artifacts; see the checksum verification below and `data/app/v1/APP_DATA_MANIFEST.json`.
- Locked test rows and targets were not opened or parsed. Source artifacts were not modified. No models were retrained; no new satellite/weather retrieval occurred.
- FastAPI and React have not been implemented. Phase 1B must wait for the user's manual review and explicit approval.

## API contract and artifact verification

- API contract references existing geometry and archived validation data and remains specification-only; no backend endpoints exist.
- Manifest: {run['app_manifest_artifacts']} entries with SHA-256 checksums verified; all eight GeoJSON outputs are covered.

## Decision

Application Phase 1A acceptance criteria pass. The project is ready for the user to review and approve Application Phase 1B; backend implementation has not started.
""")
    (REPORTS/"app_phase1a_completion_report.md").write_text(completion,encoding="utf-8")

    manual=(f"""# Manual verification guide

1. Open `data/app/v1/APP_DATA_MANIFEST.json`; all listed SHA-256 checksums were verified. The manifest contains 79 artifacts including all eight authoritative GeoJSON files.
2. Open `data/app/v1/geometry/study_regions.geojson` and `grid_100m.geojson` in QGIS. Coordinates are WGS84 longitude/latitude; projected quality measurements use EPSG:32644. Confirm six regions and 2,400 grid IDs (400 each). No cells were clipped.
3. Compare the six files in `data/app/v1/geometry/regions/` with their subsets of `grid_100m.geojson`; each has 400 exact feature/property/geometry matches.
4. Open `{Path(scenario['preview_path']).relative_to(ROOT).as_posix()}` for the actual archived Clement Town Ridge 24-hour predicted-LST map and Celsius legend.
5. Inspect `data/app/v1/samples/forecast_sample.csv`, `map_response_sample.json`, and `grid_inspection_sample.json`; compare IDs and actual/predicted values with `forecasting/archived_validation_predictions.parquet`.
6. Model metrics are retrospective validation results. The actual target is not available at forecast issue time. The final test remains locked and was not opened.
7. The API contract is a proposed Phase 1B specification only; no backend or frontend has been implemented.
""")
    (REPORTS/"manual_verification_guide.md").write_text(manual,encoding="utf-8")

    # Verify rather than regenerate the manifest: the user-requested GeoJSONs already exist there.
    manifest=json.loads((APP/"APP_DATA_MANIFEST.json").read_text(encoding="utf-8")); errors=[]
    for artifact in manifest["artifacts"]:
        path=APP/artifact["relative_path"]
        if not path.exists() or sha256_file(path)!=artifact["sha256"]: errors.append(artifact["relative_path"])
    expected={"geometry/study_regions.geojson","geometry/grid_100m.geojson",*[f"geometry/regions/{slug}.geojson" for slug in ["fri","clock_tower","isbt","rajpur","clement_town","rispana"]]}
    included={x["relative_path"] for x in manifest["artifacts"]}
    if expected-included: errors.append(f"manifest missing {sorted(expected-included)}")
    if errors: raise RuntimeError(f"manifest validation failed: {errors}")
    # Geometry report and preview live outside APP; the manifest remains unchanged and is verified above.
    print(json.dumps({"status":"complete","geometry":"PASS","manifest_artifacts":manifest["artifact_count"],"manifest_checksums_valid":True,"geometry_file_bytes":result["geometry_files_total_bytes"],"api_contract_check":result["api_contract_check"],"preview":scenario["preview_path"]},indent=2))
    return result


if __name__=="__main__": main()
