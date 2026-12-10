from __future__ import annotations
import numpy as np
import pandas as pd
from ..errors import APIError
from ..store import DataStore, FORECAST_DISPLAY
from ..utils.datetime_utils import parse_utc
from ..utils.serialization import json_safe


def validate_horizon(horizon:int):
    if horizon not in (24,48,72): raise APIError(400,"UNSUPPORTED_HORIZON","Forecast horizon must be 24, 48, or 72 hours.")


def filter_availability(store:DataStore,region=None,model=None,horizon=None,target=None):
    r=store.normalize_region(region)["region_name"] if region else None
    if model: store.model(model)
    if horizon is not None: validate_horizon(horizon)
    t=parse_utc(target,"target_acquisition_time_utc") if target is not None else None
    rows=[]
    for item in store.availability_rows():
        if r and item.get("region")!=r: continue
        if model and item.get("model")!=model: continue
        if horizon is not None and int(item.get("forecast_horizon_hours",-1))!=horizon: continue
        if t is not None and pd.Timestamp(item["target_acquisition_time_utc"]).tz_convert("UTC")!=pd.Timestamp(t): continue
        rows.append({"region_name":item["region"],"region_id":item["region_id"],"model_id":item["model"],
          "model_display_name":FORECAST_DISPLAY[item["model"]],"forecast_horizon_hours":int(item["forecast_horizon_hours"]),
          "forecast_issue_time_utc":pd.Timestamp(item["forecast_issue_time_utc"]).tz_convert("UTC").isoformat(),
          "target_acquisition_time_utc":pd.Timestamp(item["target_acquisition_time_utc"]).tz_convert("UTC").isoformat(),
          "available_grid_cells":int(item["available_grid_cells"]),"total_assigned_grid_cells":int(item.get("expected_grid_cells",400)),
          "missing_grid_cells":int(item.get("missing_grid_cells",400-int(item["available_grid_cells"]))),
          "coverage_pct":float(item["coverage_pct"]),"status":"archived_validation_forecast"})
    return rows


def select_forecast(store:DataStore,region:str,model:str,horizon:int,target:str|pd.Timestamp,issue:str|None=None):
    region_meta=store.normalize_region(region); model_meta=store.model(model); validate_horizon(horizon)
    target_dt=parse_utc(target,"target_acquisition_time_utc")
    issue_dt=parse_utc(issue,"forecast_issue_time_utc") if issue else None
    frame=store.prediction_frame()
    mask=(frame["region_name"].eq(region_meta["region_name"]) & frame["model_name"].eq(model) &
          frame["forecast_horizon_hours"].eq(horizon) & frame["__target_acquisition_time"].eq(pd.Timestamp(target_dt)))
    selected=frame.loc[mask]
    if issue_dt is not None: selected=selected.loc[selected["__forecast_issue_time"].eq(pd.Timestamp(issue_dt))]
    if selected.empty: raise APIError(404,"FORECAST_NOT_AVAILABLE","The selected archived forecast combination is unavailable.")
    issues=selected["__forecast_issue_time"].drop_duplicates()
    if len(issues)>1: raise APIError(400,"AMBIGUOUS_FORECAST","More than one archived issue matches; provide forecast_issue_time_utc.")
    if selected["grid_id"].duplicated().any(): raise APIError(503,"FORECAST_DATA_INVALID","Archived forecast keys are not unique for this selection.")
    cat=pd.read_parquet(store.path("geometry/grid_catalog.parquet"),columns=["grid_id","region_name","region_id"])
    expected=set(cat.loc[cat["region_name"].eq(region_meta["region_name"]),"grid_id"].astype(str))
    have=set(selected["grid_id"].astype(str)); missing=sorted(expected-have)
    return region_meta,model_meta,selected.sort_values("grid_id").copy(),missing,target_dt,issues.iloc[0].to_pydatetime()


def map_response(selection):
    region,model,rows,missing,target,issue=selection
    cells=[]
    for r in rows.itertuples(index=False):
        cells.append({"grid_id":str(r.grid_id),"region_name":r.region_name,"predicted_LST_Celsius":r.predicted_LST_Celsius,
          "actual_LST_Celsius_retrospective":r.actual_LST_Celsius,
          "prediction_error_predicted_minus_actual_Celsius":r.signed_error_Celsius,"availability_status":"available"})
    available=len(cells); expected=int(region["grid_cell_count"])
    return {"application_mode":"Archived validation forecast demonstration","region":region["region_name"],"model_id":model["model_id"],
      "model_display_name":model["display_name"],"forecast_horizon_hours":int(rows["forecast_horizon_hours"].iloc[0]),
      "forecast_issue_time_utc":pd.Timestamp(issue).isoformat(),"target_acquisition_time_utc":pd.Timestamp(target).isoformat(),
      "coverage":{"expected_grid_cells":expected,"available_grid_cells":available,"missing_grid_cells":expected-available,"coverage_pct":round(100*available/expected,4)},
      "missing_grid_ids":missing,"prediction_error_convention":"predicted_LST_Celsius - actual_LST_Celsius; actual is retrospective",
      "cells":cells}


def summary_response(selection):
    region,model,rows,missing,target,issue=selection
    pred=rows["predicted_LST_Celsius"].astype(float); actual=rows["actual_LST_Celsius"].astype(float)
    error=rows["signed_error_Celsius"].astype(float); n=int(len(rows)); expected=int(region["grid_cell_count"])
    paired=pred.notna()&actual.notna(); paired_error=error[paired]
    metrics={"mean_predicted_LST_Celsius":float(pred.mean()),"minimum_predicted_LST_Celsius":float(pred.min()),
      "maximum_predicted_LST_Celsius":float(pred.max()),"median_predicted_LST_Celsius":float(pred.median()),
      "standard_deviation_predicted_LST_Celsius":float(pred.std(ddof=1)) if n>1 else None,
      "predicted_LST_percentiles_Celsius":{"p10":float(pred.quantile(.1)),"p90":float(pred.quantile(.9))},
      "retrospective_evaluation":{"paired_observation_count":int(paired.sum()),
       "mean_actual_LST_Celsius":float(actual[paired].mean()) if paired.any() else None,
       "MAE_Celsius":float(np.abs(paired_error).mean()) if len(paired_error) else None,
       "RMSE_Celsius":float(np.sqrt(np.square(paired_error).mean())) if len(paired_error) else None,
       "mean_signed_error_predicted_minus_actual_Celsius":float(paired_error.mean()) if len(paired_error) else None,
       "status":"retrospective_validation_outcome"}}
    return {"application_mode":"Archived validation forecast demonstration","region":region["region_name"],"model_id":model["model_id"],
      "forecast_horizon_hours":int(rows["forecast_horizon_hours"].iloc[0]),"forecast_issue_time_utc":pd.Timestamp(issue).isoformat(),
      "target_acquisition_time_utc":pd.Timestamp(target).isoformat(),"coverage":{"expected_grid_cells":expected,
       "available_grid_cells":n,"missing_grid_cells":expected-n,"coverage_pct":round(100*n/expected,4)},"metrics":metrics,
      "metric_cohort":"selected available cells only; not overall model validation metrics"}
