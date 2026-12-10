"""Create offline, coverage-aware, archived-validation front-end data exports."""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
from src.final_dataset_preparation import ROOT

DEMO=ROOT/"data/demo/ml_phase2"
GEOMETRY_INFO={
 "local_grid_metadata_path":"data/raw/grid/grid_metadata.parquet",
 "local_region_geometry_paths":[],
 "grid_metadata_columns":["grid_id","region_id","region_name","latitude","longitude","easting","northing","inside_fraction","cell_area_m2","cell_size_m"],
 "grid_metadata_contains_polygon_geometry":False,
 "grid_geometry_asset":"projects/subtle-osprey-517216-v7/assets/Dehradun_Grid_100m",
 "region_geometry_asset":"projects/subtle-osprey-517216-v7/assets/Dehradun_Study_Regions",
 "crs_note":"The local metadata parquet has no embedded CRS metadata or geometry column. The earlier spatial audit verified projected easting/northing against EPSG:32644 and geographic latitude/longitude are WGS84. Polygon boundaries are not available as local vector files; the existing GEE assets remain authoritative. No geometry export was started."
}

def export_demo(valid,valid_meta,predictions,comparison,region_metrics,horizon_metrics,importance,selected_model):
    DEMO.mkdir(parents=True,exist_ok=True)
    feature_cols=[c for c in ["NDVI","NDBI","NDWI","elevation_m","previous_LST_Celsius","LST_age_days","satellite_index_age_days","forecast_air_temperature","forecast_solar_radiation","forecast_precipitation","forecast_cloud_cover","lagged_7day_rainfall_mm","month","forecast_horizon_hours"] if c in valid]
    feature_cols=[c for c in feature_cols if c not in predictions.columns]
    features=valid[["record_id",*feature_cols]].copy()
    full=predictions.merge(features,on="record_id",how="left",validate="many_to_one")
    meta=valid_meta[["record_id","grid_id","region_id","region_name","forecast_issue_time","target_acquisition_time","forecast_horizon_hours"]]
    full=full.drop(columns=[c for c in ["grid_id","region_id","region_name","forecast_issue_time","target_acquisition_time","forecast_horizon_hours"] if c in full]).merge(meta,on="record_id",how="left",validate="many_to_one")
    full["absolute_error_Celsius"]=(full.predicted_LST_Celsius-full.actual_LST_Celsius).abs()
    full["forecast_type"]="archived validation forecast; not live future prediction"
    full.to_parquet(DEMO/"dashboard_validation_predictions.parquet",index=False)
    selected=full[full.model_name.eq(selected_model)].copy()
    requested=["grid_id","region_name","forecast_issue_time","target_acquisition_time","forecast_horizon_hours","NDVI","NDBI","NDWI","elevation_m","previous_LST_Celsius","forecast_air_temperature","actual_LST_Celsius","predicted_LST_Celsius","absolute_error_Celsius","model_name"]
    selected[[c for c in requested if c in selected]].to_csv(DEMO/"UGI_Dashboard_Validation_Predictions.csv",index=False,float_format="%.15g")
    dates=[]
    base_meta=valid_meta.copy()
    base_meta["target_acquisition_time"]=pd.to_datetime(base_meta.target_acquisition_time,utc=True)
    selected["target_acquisition_time"]=pd.to_datetime(selected.target_acquisition_time,utc=True)
    for dt,g in base_meta.groupby("target_acquisition_time",sort=True):
        gp=selected[selected.target_acquisition_time.eq(dt)]
        dates.append({"target_acquisition_time":dt.isoformat(),"available_grid_cells":int(g.grid_id.nunique()),"prediction_rows":len(gp),"predicted_grid_cells":int(gp.grid_id.nunique()),"regions":sorted(g.region_name.dropna().unique().tolist()),"forecast_horizons":sorted(map(int,g.forecast_horizon_hours.unique()))})
    payload={"forecast_type":"archived validation forecasts; not live future forecasts","dates":dates}
    (DEMO/"dashboard_available_dates.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
    (DEMO/"dashboard_model_comparison.csv").write_text(comparison.to_csv(index=False),encoding="utf-8")
    region_metrics.to_csv(DEMO/"dashboard_region_metrics.csv",index=False);horizon_metrics.to_csv(DEMO/"dashboard_horizon_metrics.csv",index=False);importance.to_csv(DEMO/"dashboard_feature_importance.csv",index=False)
    summary={"validation_rows":len(valid),"validation_acquisitions":valid_meta.target_acquisition_time.nunique(),"models":comparison.to_dict("records"),"selected_experimental_ml_model":selected_model,"coverage_by_acquisition":dates,"test_set_used":False}
    (DEMO/"dashboard_model_metrics.json").write_text(json.dumps(summary,indent=2,default=str),encoding="utf-8")
    manifest={"dataset_version":"1.0.0","model_version":"ml_phase2_v1","forecast_type":"archived validation forecasts only","test_data_included":False,"prediction_export": "UGI_Dashboard_Validation_Predictions.csv","prediction_format":"one selected-model row per validation record","model_comparison":"dashboard_model_comparison.csv","validation_predictions_parquet":"dashboard_validation_predictions.parquet","coverage_rows":len(valid),"coverage_acquisitions":len(dates),"selected_experimental_ml_model":selected_model,"geometry":GEOMETRY_INFO,"limitations":["Forecasts are archived validation examples, not live future predictions","Coverage varies by target acquisition and does not guarantee all 2,400 cells","Local grid metadata has points and projected coordinates but no polygons","The held-out test partition was not used"]}
    (DEMO/"dashboard_demo_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    return manifest
