"""Regression metrics, common-cohort skills and grouped validation diagnostics."""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score, median_absolute_error


def metric_row(model: str, frame: pd.DataFrame, predicted_col: str="predicted_LST_Celsius") -> dict:
    d=frame.dropna(subset=["actual_LST_Celsius",predicted_col])
    if d.empty:
        return {"model_name":model,"records":0,"acquisitions":0,"MAE_Celsius":np.nan,"RMSE_Celsius":np.nan,"R2":np.nan,"bias_pred_minus_actual_Celsius":np.nan,"median_absolute_error_Celsius":np.nan,"p90_absolute_error_Celsius":np.nan,"max_absolute_error_Celsius":np.nan,"within_1C_pct":np.nan,"within_2C_pct":np.nan,"within_3C_pct":np.nan,"acquisition_balanced_MAE_Celsius":np.nan,"acquisition_balanced_RMSE_Celsius":np.nan}
    err=d[predicted_col].astype(float)-d.actual_LST_Celsius.astype(float); ae=err.abs()
    acq=pd.DataFrame({"target_acquisition_time":d.target_acquisition_time,"error":err,"absolute_error":ae}).groupby("target_acquisition_time").agg(mae=("absolute_error","mean"),rmse=("error",lambda v:float(np.sqrt(np.mean(np.square(v))))))
    return {"model_name":model,"records":len(d),"acquisitions":d.target_acquisition_time.nunique(),
        "MAE_Celsius":float(mean_absolute_error(d.actual_LST_Celsius,d[predicted_col])),
        "RMSE_Celsius":float(np.sqrt(mean_squared_error(d.actual_LST_Celsius,d[predicted_col]))),
        "R2":float(r2_score(d.actual_LST_Celsius,d[predicted_col])) if len(d)>1 else np.nan,
        "bias_pred_minus_actual_Celsius":float(err.mean()),"median_absolute_error_Celsius":float(median_absolute_error(d.actual_LST_Celsius,d[predicted_col])),
        "p90_absolute_error_Celsius":float(ae.quantile(.90)),"max_absolute_error_Celsius":float(ae.max()),
        "within_1C_pct":float((ae<=1).mean()*100),"within_2C_pct":float((ae<=2).mean()*100),"within_3C_pct":float((ae<=3).mean()*100),
        "acquisition_balanced_MAE_Celsius":float(acq.mae.mean()),"acquisition_balanced_RMSE_Celsius":float(acq.rmse.mean())}


def prediction_table(meta: pd.DataFrame, actual: pd.Series, predicted: pd.Series,
                     model_name: str, extra: pd.DataFrame|None=None) -> pd.DataFrame:
    base=meta[["record_id","grid_id","region_name","forecast_issue_time","target_acquisition_time","forecast_horizon_hours"]].copy()
    base["actual_LST_Celsius"]=np.asarray(pd.to_numeric(actual,errors="coerce"),dtype=float)
    base["predicted_LST_Celsius"]=np.asarray(pd.to_numeric(predicted,errors="coerce"),dtype=float)
    base["signed_error_Celsius"]=base.predicted_LST_Celsius-base.actual_LST_Celsius
    base["absolute_error_Celsius"]=base.signed_error_Celsius.abs(); base["model_name"]=model_name
    if extra is not None:
        if "record_id" not in extra.columns:
            raise ValueError("Prediction metadata must retain record_id for a stable one-to-one join")
        base=base.merge(extra,on="record_id",how="left",validate="one_to_one")
    return base


def grouped_metrics(predictions: pd.DataFrame, by: list[str], model_name: str|None=None) -> pd.DataFrame:
    rows=[]
    # With categorical diagnostics (pd.cut), observed=False emits empty bins;
    # those groups have no model_name value and cannot be scored.
    for key,g in predictions.groupby(by,dropna=False,sort=True,observed=True):
        if not isinstance(key,tuple): key=(key,)
        row=dict(zip(by,key)); row.update(metric_row(model_name or str(g.model_name.iloc[0]),g))
        rows.append(row)
    return pd.DataFrame(rows)


def add_skill_columns(comparison: pd.DataFrame, common: pd.DataFrame) -> pd.DataFrame:
    metrics={name:metric_row(name,g) for name,g in common.groupby("model_name")}
    persistence_mae=metrics.get("persistence",{}).get("MAE_Celsius",np.nan)
    climate_mae=metrics.get("historical_climatology",{}).get("MAE_Celsius",np.nan)
    out=comparison.copy(); out["common_cohort_MAE_Celsius"]=out.model_name.map({k:v.get("MAE_Celsius") for k,v in metrics.items()})
    out["persistence_skill"]=out.common_cohort_MAE_Celsius.map(lambda x: 1-x/persistence_mae if pd.notna(x) and persistence_mae and persistence_mae!=0 else np.nan)
    out["climatology_skill"]=out.common_cohort_MAE_Celsius.map(lambda x: 1-x/climate_mae if pd.notna(x) and climate_mae and climate_mae!=0 else np.nan)
    out["absolute_MAE_improvement_vs_persistence_Celsius"]=persistence_mae-out.common_cohort_MAE_Celsius
    out["absolute_MAE_improvement_vs_climatology_Celsius"]=climate_mae-out.common_cohort_MAE_Celsius
    return out
