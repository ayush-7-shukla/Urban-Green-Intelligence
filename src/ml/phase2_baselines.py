"""Internal-fold baselines, including fold-specific issue-time climatologies."""
from __future__ import annotations
import gc
from pathlib import Path
import numpy as np
import pandas as pd
from src.final_dataset_preparation import ROOT
from src.ml.baselines import build_climatology_reference,persistence,predict_climatology
from src.ml.evaluation import metric_row

MODEL_OUT=ROOT/"models/ml_phase2_v1/cv_climatology"
REPORT_OUT=ROOT/"reports/ml_phase2"

def run_internal_baselines(train,meta,folds):
    MODEL_OUT.mkdir(parents=True,exist_ok=True); rows=[]; pred_parts=[]
    meta=meta[["record_id","grid_id","region_name","forecast_issue_time","target_acquisition_time"]].copy()
    meta.forecast_issue_time=pd.to_datetime(meta.forecast_issue_time,utc=True);meta.target_acquisition_time=pd.to_datetime(meta.target_acquisition_time,utc=True)
    data=train.merge(meta,on="record_id",validate="one_to_one").set_index("record_id",drop=False)
    for fold in folds:
        va=data.loc[fold["validation_record_ids"]].copy(); cutoff=pd.to_datetime(fold["earliest_validation_issue_time"],utc=True)
        ref_path=MODEL_OUT/f"{fold['fold_id']}_reference.parquet"
        if ref_path.exists():
            reference=pd.read_parquet(ref_path)
            prior=pd.to_datetime(reference.reference_cutoff_issue_time_utc,utc=True).dropna().unique()
            if len(prior)!=1 or pd.Timestamp(prior[0])!=cutoff: reference=pd.DataFrame()
        else: reference=pd.DataFrame()
        if reference.empty:
            history,reference=build_climatology_reference(cutoff)
            reference.to_parquet(ref_path,index=False)
            del history;gc.collect()
        climate=predict_climatology(va.reset_index(drop=True),reference)
        base=pd.DataFrame({"record_id":va.record_id.to_numpy(),"grid_id":va.grid_id.to_numpy(),"region_name":va.region_name.to_numpy(),
          "forecast_issue_time":va.forecast_issue_time.to_numpy(),"target_acquisition_time":va.target_acquisition_time.to_numpy(),
          "forecast_horizon_hours":va.forecast_horizon_hours.to_numpy(),"actual_LST_Celsius":va.target_LST_Celsius.to_numpy()})
        base["target_acquisition_time"]=pd.to_datetime(base.target_acquisition_time,utc=True)
        persist=base.copy();persist["model_name"]="persistence";persist["predicted_LST_Celsius"]=pd.to_numeric(va.previous_LST_Celsius).to_numpy()
        clim=base.merge(climate,on="record_id",validate="one_to_one");clim["model_name"]="historical_climatology"
        for name,frame in [("persistence",persist),("historical_climatology",clim)]:
            frame["signed_error_Celsius"]=frame.predicted_LST_Celsius-frame.actual_LST_Celsius
            frame["absolute_error_Celsius"]=frame.signed_error_Celsius.abs()
            metric=metric_row(name,frame)
            rows.append({"fold_id":fold["fold_id"],**metric,"climatology_nonnull_predictions":int(frame.predicted_LST_Celsius.notna().sum()) if name=="historical_climatology" else len(frame),"climatology_cutoff":str(cutoff)})
            pred_parts.append(frame)
    metrics=pd.DataFrame(rows);preds=pd.concat(pred_parts,ignore_index=True)
    metrics.to_csv(REPORT_OUT/"internal_baseline_fold_metrics.csv",index=False)
    preds.to_csv(REPORT_OUT/"internal_baseline_oof_predictions.csv",index=False)
    return metrics,preds
