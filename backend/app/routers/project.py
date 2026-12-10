from __future__ import annotations
from fastapi import APIRouter, Depends
from ..dependencies import get_store
from ..store import DataStore, FORECAST_DISPLAY
from ..utils.serialization import envelope

router=APIRouter(prefix="/project",tags=["Project"])


@router.get("/summary",summary="Dashboard overview")
def summary(store:DataStore=Depends(get_store)):
    obj=dict(store.read_json("summary"))
    models=store.model_registry(); regions=store.regions
    geom=store.startup_result.get("geometry_available",False)
    obj.pop("locked_test_record_count_from_manifest_metadata_only",None)
    obj["study_region_count"]=len(regions); obj["unique_grid_cell_count"]=sum(int(r["grid_cell_count"]) for r in regions)
    obj["forecasting_methods"]=[{"model_id":m["model_id"],"display_name":m["display_name"]} for m in models]
    obj["geometry_data_ready"]=bool(geom)
    obj["archived_forecast_only"]=True
    obj["model_evaluation_summary"]={"strongest_overall_validation_benchmark":obj.get("best_overall_validation_benchmark"),
      "recommended_experimental_ml_model":obj.get("recommended_experimental_ML_model"),"lowest_row_level_ml_validation_mae":obj.get("lowest_row_level_ML_validation_MAE")}
    qa=store.config.project_root/"reports/app_phase1a/local_geometry_acceptance.json"
    if qa.is_file():
        import json
        q=json.loads(qa.read_text(encoding="utf-8")); obj["spatial_area_measurements"]={
          "nominal_full_grid_area_km2":q["nominal_study_area_m2"]/1e6,
          "projected_full_cell_polygon_area_km2":q["projected_grid_area_m2"]["total_full_cell_area"]/1e6,
          "projected_study_region_area_km2":q["projected_region_area_total_m2"]/1e6,
          "grid_area_intersecting_assigned_regions_km2":q["grid_area_intersecting_assigned_regions_m2"]/1e6,
          "measurement_crs":q["projected_crs"]}
    return envelope(obj,{"data_version":obj.get("app_data_version"),"locked_test_included":False})


@router.get("/metadata",summary="Application metadata and limitations")
def metadata(store:DataStore=Depends(get_store)):
    obj=store.read_json("config/application_metadata.json")
    return envelope(obj,{"source":"verified application metadata","test_targets_exposed":False})


@router.get("/regions",summary="Available study regions")
def regions(store:DataStore=Depends(get_store)):
    return envelope(store.regions,{"count":len(store.regions),"coordinate_order":"WGS84 longitude, latitude","measurement_crs":"EPSG:32644"})
