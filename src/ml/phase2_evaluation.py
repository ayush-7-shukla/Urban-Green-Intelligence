"""Validation-only alignment, scoring and diagnostic helpers for Phase 2."""
from __future__ import annotations
import numpy as np
import pandas as pd
from src.ml.evaluation import metric_row,grouped_metrics

META_OUT=["record_id","grid_id","region_id","region_name","latitude","longitude","forecast_issue_time","target_time","target_acquisition_time","forecast_horizon_hours"]

def aligned_prediction_table(feature_data:pd.DataFrame,metadata:pd.DataFrame,prediction:pd.DataFrame,model_name:str,version="ml_phase2_v1"):
    if feature_data.record_id.duplicated().any() or metadata.record_id.duplicated().any() or prediction.record_id.duplicated().any():
        raise ValueError("Predictions, features and metadata require unique record_id keys")
    expected=set(feature_data.record_id); actual=set(metadata.record_id); got=set(prediction.record_id)
    if expected!=actual or expected!=got: raise ValueError("Prediction, metadata and expected feature record sets differ")
    feature_cols=[c for c in ["LST_age_days","satellite_index_age_days"] if c in feature_data.columns]
    base=metadata[META_OUT].merge(feature_data[["record_id","target_LST_Celsius",*feature_cols]],on="record_id",validate="one_to_one")
    out=base.merge(prediction[["record_id","predicted_LST_Celsius"]],on="record_id",validate="one_to_one")
    if len(out)!=len(feature_data): raise ValueError("Prediction count does not match expected records")
    y=feature_data.set_index("record_id").loc[out.record_id,"target_LST_Celsius"].to_numpy(dtype=float)
    if not np.allclose(y,out.target_LST_Celsius.to_numpy(dtype=float),rtol=0,atol=1e-12): raise ValueError("Actual target alignment changed during join")
    pred=out.predicted_LST_Celsius.to_numpy(dtype=float)
    if not np.isfinite(pred).all(): raise ValueError("Validation prediction contains null or infinite values")
    delta=(pd.to_datetime(out.target_time,utc=True)-pd.to_datetime(out.forecast_issue_time,utc=True)).dt.total_seconds()/3600
    if not np.allclose(delta,out.forecast_horizon_hours,atol=1e-8): raise ValueError("Validation issue/target/horizon alignment failed")
    if "forecast_horizon_hours" in feature_data:
        fh=feature_data.set_index("record_id").loc[out.record_id,"forecast_horizon_hours"].to_numpy(dtype=float)
        if not np.allclose(fh,out.forecast_horizon_hours.to_numpy(dtype=float),atol=1e-8): raise ValueError("Feature and metadata forecast horizons differ")
    out=out.rename(columns={"target_LST_Celsius":"actual_LST_Celsius"})
    out["signed_error_Celsius"]=out.predicted_LST_Celsius-out.actual_LST_Celsius
    out["absolute_error_Celsius"]=out.signed_error_Celsius.abs();out["model_name"]=model_name;out["model_version"]=version
    return out

def score_predictions(predictions:pd.DataFrame)->pd.DataFrame:
    rows=[]
    for name,g in predictions.groupby("model_name",sort=True): rows.append(metric_row(name,g))
    return pd.DataFrame(rows)

def diagnostic_groups(predictions:pd.DataFrame,thresholds:dict):
    d=predictions.copy()
    d["target_season"]=pd.to_datetime(d.target_acquisition_time,utc=True).dt.month.map({12:"winter",1:"winter",2:"winter",3:"spring",4:"spring",5:"spring",6:"summer",7:"summer",8:"summer",9:"autumn",10:"autumn",11:"autumn"})
    horizon=grouped_metrics(d,["model_name","forecast_horizon_hours"])
    region=grouped_metrics(d,["model_name","region_name"])
    acquisition=grouped_metrics(d,["model_name","target_acquisition_time"])
    age_frames=[]
    for col,label in [("LST_age_days","previous_LST_age_group"),("satellite_index_age_days","satellite_index_age_group")]:
        if col not in d:
            continue
        q=d.copy();q[label]=pd.cut(q[col],[-np.inf,10,20,32,45,60],labels=["<=10d",">10 to 20d",">20 to 32d",">32 to 45d",">45 to 60d"],include_lowest=True)
        a=grouped_metrics(q,["model_name",label]).rename(columns={label:"age_group"});a["age_feature"]=col;age_frames.append(a)
    age=pd.concat(age_frames,ignore_index=True) if age_frames else pd.DataFrame()
    t=d.copy(); t["temperature_range"]=pd.cut(t.actual_LST_Celsius,[-np.inf,thresholds["p33"],thresholds["p67"],thresholds["p90"],np.inf],labels=["cool","moderate","hot","extreme"],right=False)
    temp=grouped_metrics(t,["model_name","temperature_range"])
    return {"horizon_metrics":horizon,"region_metrics":region,"acquisition_metrics":acquisition,"observation_age_metrics":age,"temperature_range_metrics":temp},t
