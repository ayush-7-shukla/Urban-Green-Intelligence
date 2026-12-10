"""Run the approved initial ML experiments on train, assess on validation, never test."""
from __future__ import annotations

import ctypes, gc, hashlib, importlib.metadata as im, json, os, platform, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import sklearn
import xgboost as xgb
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import RandomForestRegressor
from threadpoolctl import threadpool_limits

from src.final_dataset_preparation import ROOT
from src.ml.baselines import build_climatology_reference, persistence, predict_climatology, SEASON_MAP
from src.ml.evaluation import metric_row, prediction_table, grouped_metrics, add_skill_columns
from src.ml.feature_config import EFFECTIVE_FEATURES, CONFIGURATIONS, TARGET
from src.ml.model_registry import MODEL_DIR, save_joblib, save_xgboost, sha256
from src.ml.prefit_validation import OUT, _read_split, run_prefit_audit

VAL_DIR=ROOT/"data/predictions/ml_phase1/validation"
TRAIN_DIR=ROOT/"data/predictions/ml_phase1/train"
FIG_DIR=ROOT/"reports/figures/ml_phase1"
REPORT_DIR=ROOT/"reports/ml_phase1"
SEED=42
N_JOBS=1


def resource_profile()->dict:
    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
    mem=MEMORYSTATUSEX();mem.dwLength=ctypes.sizeof(mem);ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
    return {"cpu_count":os.cpu_count(),"total_memory_gb":round(mem.ullTotalPhys/2**30,3),"available_memory_gb":round(mem.ullAvailPhys/2**30,3),"memory_load_percent":mem.dwMemoryLoad,"worker_limit":N_JOBS}


def _enrich(meta:pd.DataFrame)->pd.DataFrame:
    cols=["record_id","LST_age_days","satellite_index_age_days","month","previous_LST_Celsius","latitude","longitude"]
    out=meta[[c for c in cols if c in meta]].copy()
    out["target_season"]=pd.to_numeric(out.month).map(SEASON_MAP)
    return out


def _prediction_exports(train_preds:dict[str,pd.DataFrame],val_preds:dict[str,pd.DataFrame])->None:
    TRAIN_DIR.mkdir(parents=True,exist_ok=True);VAL_DIR.mkdir(parents=True,exist_ok=True)
    names={"persistence":"persistence","historical_climatology":"climatology","linear_regression":"linear_regression","random_forest":"random_forest","xgboost":"xgboost"}
    for name,frame in train_preds.items(): frame.to_csv(TRAIN_DIR/f"{names[name]}_train_predictions.csv",index=False,float_format="%.15g")
    for name,frame in val_preds.items(): frame.to_csv(VAL_DIR/f"{names[name]}_validation_predictions.csv",index=False,float_format="%.15g")
    long=pd.concat(val_preds.values(),ignore_index=True,sort=False)
    keycols=["record_id","grid_id","region_name","forecast_issue_time","target_acquisition_time","forecast_horizon_hours","actual_LST_Celsius"]
    wide=long[keycols+ ["model_name","predicted_LST_Celsius"]].pivot(index=keycols,columns="model_name",values="predicted_LST_Celsius").reset_index()
    wide.columns=[(f"predicted_{c}" if c in names else c) for c in wide.columns]
    wide.to_csv(VAL_DIR/"UGI_All_Model_Validation_Predictions.csv",index=False,float_format="%.15g")
    long.to_csv(VAL_DIR/"UGI_All_Model_Validation_Predictions_Long.csv",index=False,float_format="%.15g")


def _group_output(preds:pd.DataFrame)->dict[str,pd.DataFrame]:
    outputs={}
    outputs["horizon_metrics"]=grouped_metrics(preds,["model_name","forecast_horizon_hours"])
    outputs["region_metrics"]=grouped_metrics(preds,["model_name","region_name"])
    outputs["acquisition_metrics"]=grouped_metrics(preds,["model_name","target_acquisition_time"])
    outputs["month_metrics"]=grouped_metrics(preds,["model_name","month"])
    outputs["season_metrics"]=grouped_metrics(preds,["model_name","target_season"])
    # Fixed training-only target quantiles define validation temperature diagnostics.
    return outputs


def _age_diagnostics(preds:pd.DataFrame)->pd.DataFrame:
    rows=[]
    age_bins=[-np.inf,10,20,32,45,60]
    age_labels=["<=10d",">10 to 20d",">20 to 32d",">32 to 45d",">45 to 60d"]
    for feature,label in [("LST_age_days","previous_LST_age_group"),("satellite_index_age_days","satellite_index_age_group")]:
        d=preds.copy();d[label]=pd.cut(pd.to_numeric(d[feature]),bins=age_bins,labels=age_labels,include_lowest=True,right=True)
        rows.append(grouped_metrics(d,["model_name",label]).rename(columns={label:"age_group"}).assign(age_feature=feature))
    return pd.concat(rows,ignore_index=True)


def _temp_diagnostics(preds:pd.DataFrame,train:pd.DataFrame)->tuple[pd.DataFrame,dict]:
    q=train[TARGET].quantile([.33,.67,.90]).to_dict(); a,b,c=map(float,[q[.33],q[.67],q[.90]])
    d=preds.copy();d["temperature_bin"]=pd.cut(d.actual_LST_Celsius,[-np.inf,a,b,c,np.inf],labels=["cool_below_train_p33","moderate_train_p33_p67","hot_train_p67_p90","extreme_at_or_above_train_p90"],right=False)
    return grouped_metrics(d,["model_name","temperature_bin"]),{"training_p33_C":a,"training_p67_C":b,"training_p90_C":c,"bins":"[−inf,p33), [p33,p67), [p67,p90), [p90,+inf); thresholds fitted from training target only"}


def _make_plots(comparison:pd.DataFrame,train_metrics:pd.DataFrame,val_preds:pd.DataFrame,
                groups:dict[str,pd.DataFrame],temp_metrics:pd.DataFrame,age_metrics:pd.DataFrame,
                importances:dict[str,pd.DataFrame],coefficients:pd.DataFrame,
                valmeta:pd.DataFrame,best_model:str)->list[str]:
    FIG_DIR.mkdir(parents=True,exist_ok=True); files=[]
    order=comparison.sort_values("validation_MAE_Celsius").model_name.tolist()
    for metric,filename,title,ylabel in [("validation_MAE_Celsius","validation_mae_comparison.png","Validation MAE by method","MAE (°C)"),("validation_RMSE_Celsius","validation_rmse_comparison.png","Validation RMSE by method","RMSE (°C)"),("validation_R2","validation_r2_comparison.png","Validation R² by method","R² (not accuracy)")]:
        d=comparison.set_index("model_name").loc[order]
        fig,ax=plt.subplots(figsize=(9,5));d[metric].plot.bar(ax=ax,color="#39856e");ax.set_title(title);ax.set_ylabel(ylabel);ax.set_xlabel("");ax.tick_params(axis="x",rotation=25);fig.tight_layout();p=FIG_DIR/filename;fig.savefig(p,dpi=160);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    mm=train_metrics.merge(comparison[["model_name","validation_MAE_Celsius","validation_RMSE_Celsius","validation_R2"]],on="model_name",how="inner")
    fitted=mm[mm.model_name.isin(["linear_regression","random_forest","xgboost"])]
    fig,axes=plt.subplots(1,3,figsize=(15,5))
    for ax,traincol,valcol,title in [(axes[0],"train_MAE_Celsius","validation_MAE_Celsius","MAE"),(axes[1],"train_RMSE_Celsius","validation_RMSE_Celsius","RMSE"),(axes[2],"train_R2","validation_R2","R²")]:
        idx=np.arange(len(fitted));ax.plot(idx,fitted[traincol],"o-",label="train");ax.plot(idx,fitted[valcol],"o-",label="validation");ax.set_xticks(idx,fitted.model_name,rotation=25);ax.set_title(title);ax.legend()
    fig.suptitle("Training versus validation performance");fig.tight_layout();p=FIG_DIR/"training_vs_validation.png";fig.savefig(p,dpi=160);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    models=["linear_regression","random_forest","xgboost"]
    fig,axes=plt.subplots(1,3,figsize=(15,5))
    for ax,name in zip(axes,models):
        d=val_preds[val_preds.model_name.eq(name)].dropna(subset=["predicted_LST_Celsius"]);ax.scatter(d.actual_LST_Celsius,d.predicted_LST_Celsius,s=5,alpha=.2);lo=min(d.actual_LST_Celsius.min(),d.predicted_LST_Celsius.min());hi=max(d.actual_LST_Celsius.max(),d.predicted_LST_Celsius.max());ax.plot([lo,hi],[lo,hi],"k--",linewidth=1);ax.set_title(name);ax.set_xlabel("Actual LST (°C)");ax.set_ylabel("Predicted LST (°C)")
    fig.tight_layout();p=FIG_DIR/"validation_actual_vs_predicted.png";fig.savefig(p,dpi=160);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    fig,axes=plt.subplots(2,3,figsize=(15,9))
    names=["persistence","historical_climatology","linear_regression","random_forest","xgboost"]
    for ax,name in zip(axes.flat,names):
        d=val_preds[val_preds.model_name.eq(name)].dropna(subset=["predicted_LST_Celsius"]);ax.hist(d.signed_error_Celsius,bins=45,color="#5487a5",alpha=.85);ax.axvline(0,color="black",linestyle="--");ax.set_title(name);ax.set_xlabel("Predicted − actual LST (°C)")
    axes.flat[-1].axis("off");fig.tight_layout();p=FIG_DIR/"validation_residual_distributions.png";fig.savefig(p,dpi=160);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    fig,axes=plt.subplots(1,3,figsize=(15,5))
    for ax,name in zip(axes,models):
        d=val_preds[val_preds.model_name.eq(name)].dropna(subset=["predicted_LST_Celsius"]);ax.scatter(d.predicted_LST_Celsius,d.signed_error_Celsius,s=5,alpha=.18);ax.axhline(0,color="black",linestyle="--");ax.set_title(name);ax.set_xlabel("Predicted LST (°C)");ax.set_ylabel("Residual (predicted − actual, °C)")
    fig.tight_layout();p=FIG_DIR/"validation_residual_vs_predicted.png";fig.savefig(p,dpi=160);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    for key,filename,title,xcol in [("horizon_metrics","horizon_wise_mae.png","Horizon-wise validation MAE","forecast_horizon_hours"),("region_metrics","region_wise_mae.png","Region-wise validation MAE","region_name"),("acquisition_metrics","acquisition_wise_mae.png","Acquisition-wise validation MAE","target_acquisition_time")]:
        d=groups[key];fig,ax=plt.subplots(figsize=(12,6))
        for name,g in d.groupby("model_name"):
            g=g.sort_values(xcol);ax.plot(g[xcol].astype(str),g.MAE_Celsius,marker="o",label=name)
        ax.set_title(title);ax.set_ylabel("MAE (°C)");ax.tick_params(axis="x",rotation=45);ax.legend(ncol=2);fig.tight_layout();p=FIG_DIR/filename;fig.savefig(p,dpi=150);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    for feature in ["LST_age_days","satellite_index_age_days"]:
        d=val_preds
        fig,axes=plt.subplots(1,3,figsize=(15,4.5))
        for ax,name in zip(axes,["linear_regression","random_forest","xgboost"]):
            s=d[d.model_name.eq(name)];ax.scatter(s[feature],s.absolute_error_Celsius,s=5,alpha=.17);ax.set_title(name);ax.set_xlabel(f"{feature} (days)");ax.set_ylabel("Absolute error (°C)")
        fig.suptitle("Observation age and error (descriptive; not causal)");fig.tight_layout();p=FIG_DIR/f"{feature}_versus_error.png";fig.savefig(p,dpi=150);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    fig,ax=plt.subplots(figsize=(11,5));
    for name,g in temp_metrics.groupby("model_name"):
        g=g.sort_values("temperature_bin");ax.plot(g.temperature_bin.astype(str),g.MAE_Celsius,marker="o",label=name)
    ax.set_title("Validation error by training-defined target-temperature bins");ax.set_ylabel("MAE (°C)");ax.set_xlabel("Observed validation target bin (°C)");ax.tick_params(axis="x",rotation=20);ax.legend();fig.tight_layout();p=FIG_DIR/"temperature_range_mae.png";fig.savefig(p,dpi=150);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    for name,imp in importances.items():
        d=imp.sort_values("importance",ascending=True).tail(13);fig,ax=plt.subplots(figsize=(8,6));ax.barh(d.feature,d.importance,color="#8c6bb1");ax.set_title(f"{name.replace('_',' ').title()} preliminary importance");ax.set_xlabel("Importance (not causal)");fig.tight_layout();p=FIG_DIR/f"{name}_feature_importance.png";fig.savefig(p,dpi=150);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    d=coefficients.sort_values("coefficient_per_training_SD");fig,ax=plt.subplots(figsize=(9,6));ax.barh(d.feature,d.coefficient_per_training_SD,color="#bf7f3f");ax.set_title("Linear regression standardized coefficients");ax.set_xlabel("°C change per one training standard deviation; not causal");fig.tight_layout();p=FIG_DIR/"linear_regression_coefficients.png";fig.savefig(p,dpi=150);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    # Reproducible representative validation dates: earliest, median and latest, not selected by accuracy.
    dates=sorted(pd.to_datetime(valmeta.target_acquisition_time,utc=True).unique());selected=[dates[0],dates[len(dates)//2],dates[-1]]
    pred=val_preds[val_preds.model_name.eq(best_model)].copy();pred["target_acquisition_time"]=pd.to_datetime(pred.target_acquisition_time,utc=True)
    md=valmeta.copy();md["target_acquisition_time"]=pd.to_datetime(md.target_acquisition_time,utc=True)
    # Validation prediction rows already carry coordinates from the split metadata.
    lo=min(pred.actual_LST_Celsius.min(),pred.predicted_LST_Celsius.min());hi=max(pred.actual_LST_Celsius.max(),pred.predicted_LST_Celsius.max());maxerr=pred.signed_error_Celsius.abs().max()
    for i,date in enumerate(selected,1):
        d=pred[(pred.target_acquisition_time.eq(date))].dropna(subset=["latitude","longitude","predicted_LST_Celsius"])
        if d.empty: continue
        fig,axes=plt.subplots(1,3,figsize=(15,5))
        for ax,col,title,cmap,vmin,vmax in [(axes[0],"actual_LST_Celsius","Observed LST (°C)","inferno",lo,hi),(axes[1],"predicted_LST_Celsius",f"{best_model} predicted LST (°C)","inferno",lo,hi),(axes[2],"signed_error_Celsius","Error: predicted − observed (°C)","coolwarm",-maxerr,maxerr)]:
            sc=ax.scatter(d.longitude,d.latitude,c=d[col],s=12,cmap=cmap,vmin=vmin,vmax=vmax);fig.colorbar(sc,ax=ax);ax.set_title(title);ax.set_xlabel("Longitude");ax.set_ylabel("Latitude")
        fig.suptitle(f"Validation spatial comparison — {date.date()} — {best_model}; no interpolation");fig.tight_layout();p=FIG_DIR/f"spatial_comparison_validation_{i}.png";fig.savefig(p,dpi=160);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    date_pred=val_preds.copy();date_pred["target_acquisition_time"]=pd.to_datetime(date_pred.target_acquisition_time,utc=True)
    date_pred=date_pred.groupby(["model_name","target_acquisition_time"],as_index=False).agg(actual=("actual_LST_Celsius","mean"),predicted=("predicted_LST_Celsius","mean"))
    for i,date in enumerate(selected,1):
        g=date_pred[date_pred.target_acquisition_time.eq(date)];fig,ax=plt.subplots(figsize=(10,5));ax.plot(g.model_name,g.actual,marker="o",label="mean observed");ax.plot(g.model_name,g.predicted,marker="s",label="mean predicted");ax.set_title(f"Mean observed/predicted LST at validation acquisition {date.date()}");ax.set_ylabel("LST (°C)");ax.tick_params(axis="x",rotation=20);ax.legend();fig.tight_layout();p=FIG_DIR/f"observed_predicted_validation_acquisition_{i}.png";fig.savefig(p,dpi=150);plt.close(fig);files.append(p.relative_to(ROOT).as_posix())
    return files


def run_ml_phase1()->dict:
    REPORT_DIR.mkdir(parents=True,exist_ok=True);MODEL_DIR.mkdir(parents=True,exist_ok=True)
    VAL_DIR.mkdir(parents=True,exist_ok=True);TRAIN_DIR.mkdir(parents=True,exist_ok=True)
    prefit=run_prefit_audit()
    train,trainmeta=_read_split("Train");valid,valmeta=_read_split("Validation")
    xtrain=train[EFFECTIVE_FEATURES].astype(float); ytrain=train[TARGET].astype(float).to_numpy()
    xvalid=valid[EFFECTIVE_FEATURES].astype(float); yvalid=valid[TARGET].astype(float).to_numpy()
    train_extra=_enrich(trainmeta);val_extra=_enrich(valmeta)
    training_predictions={};validation_predictions={};runtimes={};reload_checks={};model_sizes={};importances={}
    # Baseline A: persistence, prediction = previous observed LST; no fitted parameters.
    start=time.perf_counter(); ptrain=persistence(trainmeta); pval=persistence(valmeta); runtimes["persistence"]=time.perf_counter()-start
    training_predictions["persistence"]=prediction_table(trainmeta,train[TARGET],ptrain,"persistence",train_extra)
    validation_predictions["persistence"]=prediction_table(valmeta,valid[TARGET],pval,"persistence",val_extra)
    # Baseline B: fixed monthly/seasonal climatology with source-availability cutoff at first validation issue.
    start=time.perf_counter(); cutoff=pd.to_datetime(valmeta.forecast_issue_time,utc=True).min()
    history,reference=build_climatology_reference(cutoff)
    climate=predict_climatology(valmeta,reference);runtimes["historical_climatology"]=time.perf_counter()-start
    reference.to_csv(MODEL_DIR/"climatology_reference.csv",index=False);reference.to_parquet(MODEL_DIR/"climatology_reference.parquet",index=False)
    climate.to_csv(MODEL_DIR/"climatology_validation_reference_choices.csv",index=False)
    climate_extra=val_extra.merge(climate.drop(columns=["predicted_LST_Celsius"]),on="record_id",how="left",validate="one_to_one")
    validation_predictions["historical_climatology"]=prediction_table(valmeta,valid[TARGET],climate.predicted_LST_Celsius,"historical_climatology",climate_extra)
    # The reference table uses only history estimated available at the first validation issue.
    if reference.empty: raise ValueError("Historical climatology has no eligible reference records")
    train_configurations={}
    # Fit and release models sequentially; one native worker limits memory pressure.
    model_specs=[
        ("linear_regression", lambda:Pipeline([("standardizer",StandardScaler()),("regressor",LinearRegression())]),"sklearn Pipeline(StandardScaler fitted on training only + LinearRegression)",{}),
        ("random_forest",lambda:RandomForestRegressor(n_estimators=200,max_depth=15,min_samples_split=5,min_samples_leaf=3,max_features=1.0,random_state=SEED,n_jobs=N_JOBS),"RandomForestRegressor",{"n_estimators":200,"max_depth":15,"min_samples_split":5,"min_samples_leaf":3,"max_features":1.0,"random_state":SEED,"n_jobs":N_JOBS}),
        ("xgboost",lambda:xgb.XGBRegressor(objective="reg:squarederror",n_estimators=300,max_depth=5,learning_rate=0.05,subsample=0.8,colsample_bytree=0.8,reg_lambda=1.0,random_state=SEED,tree_method="hist",n_jobs=N_JOBS,verbosity=0),"XGBRegressor",{"objective":"reg:squarederror","n_estimators":300,"max_depth":5,"learning_rate":0.05,"subsample":0.8,"colsample_bytree":0.8,"reg_lambda":1.0,"random_state":SEED,"tree_method":"hist","n_jobs":N_JOBS})]
    for name,factory,kind,params in model_specs:
        profile=resource_profile();model=factory();start=time.perf_counter()
        with threadpool_limits(limits=N_JOBS): model.fit(xtrain,ytrain)
        runtimes[name]=time.perf_counter()-start
        trpred=np.asarray(model.predict(xtrain),dtype=float);vapred=np.asarray(model.predict(xvalid),dtype=float)
        training_predictions[name]=prediction_table(trainmeta,train[TARGET],trpred,name,train_extra)
        validation_predictions[name]=prediction_table(valmeta,valid[TARGET],vapred,name,val_extra)
        if name=="linear_regression":
            registry=save_joblib(model,name,xvalid,vapred);
            reg=model.named_steps["regressor"];scaler=model.named_steps["standardizer"]
            raw_coef=reg.coef_/scaler.scale_;raw_intercept=reg.intercept_-np.sum(reg.coef_*scaler.mean_/scaler.scale_)
            coefs=pd.DataFrame({"feature":EFFECTIVE_FEATURES,"coefficient_per_training_SD":reg.coef_,"coefficient_original_units":raw_coef,"training_mean":scaler.mean_,"training_scale":scaler.scale_})
            coefs.to_csv(MODEL_DIR/"linear_regression_coefficients.csv",index=False);(MODEL_DIR/"linear_regression_intercept.json").write_text(json.dumps({"standardized_space":float(reg.intercept_),"original_feature_units":float(raw_intercept)},indent=2))
            reload_checks[name]=registry;model_sizes[name]=registry["size_bytes"]
        elif name=="random_forest":
            registry=save_joblib(model,name,xvalid,vapred);reload_checks[name]=registry;model_sizes[name]=registry["size_bytes"]
            imp=pd.DataFrame({"feature":EFFECTIVE_FEATURES,"importance":model.feature_importances_}).sort_values("importance",ascending=False)
            imp.to_csv(MODEL_DIR/"random_forest_feature_importance.csv",index=False);importances[name]=imp
        else:
            registry=save_xgboost(model,xvalid,vapred);reload_checks[name]=registry;model_sizes[name]=registry["joblib"]["size_bytes"]+registry["native"]["size_bytes"]
            score=model.get_booster().get_score(importance_type="gain")
            imp=pd.DataFrame({"feature":EFFECTIVE_FEATURES,"importance":[float(score.get(f"f{i}",0)) for i in range(len(EFFECTIVE_FEATURES))]}).sort_values("importance",ascending=False)
            imp.to_csv(MODEL_DIR/"xgboost_feature_importance_gain.csv",index=False);importances[name]=imp
        train_configurations[name]={"class":kind,"parameters":params,"pre_fit_resource_profile":profile,"runtime_seconds":runtimes[name]}
        gc.collect()
    # Prediction export keeps climatology nulls explicit; all model comparisons use identical validation rows where possible.
    _prediction_exports(training_predictions,validation_predictions)
    train_long=pd.concat(training_predictions.values(),ignore_index=True,sort=False)
    val_long=pd.concat(validation_predictions.values(),ignore_index=True,sort=False)
    train_metrics=pd.DataFrame([metric_row(name,pred) for name,pred in training_predictions.items()]).rename(columns={c:f"train_{c}" for c in ["MAE_Celsius","RMSE_Celsius","R2","bias_pred_minus_actual_Celsius","acquisition_balanced_MAE_Celsius"]})
    val_metrics=pd.DataFrame([metric_row(name,pred) for name,pred in validation_predictions.items()])
    val_metrics.to_csv(REPORT_DIR/"validation_metrics.csv",index=False)
    train_metrics.to_csv(REPORT_DIR/"training_metrics.csv",index=False)
    comparison=val_metrics.rename(columns={"MAE_Celsius":"validation_MAE_Celsius","RMSE_Celsius":"validation_RMSE_Celsius","R2":"validation_R2","bias_pred_minus_actual_Celsius":"validation_bias_Celsius","acquisition_balanced_MAE_Celsius":"acquisition_balanced_MAE_Celsius"})
    common_ids=set.intersection(*[set(f.loc[f.predicted_LST_Celsius.notna(),"record_id"]) for f in validation_predictions.values()])
    common=val_long[val_long.record_id.isin(common_ids)].copy()
    comparison=add_skill_columns(comparison,common)
    comparison["training_rows"]=[len(train) if m in ["persistence","linear_regression","random_forest","xgboost"] else 0 for m in comparison.model_name]
    comparison["validation_rows_available"]=comparison["records"]
    comparison["training_runtime_seconds"]=comparison.model_name.map(runtimes)
    comparison["model_size_bytes"]=comparison.model_name.map({"persistence":0,"historical_climatology":int(MODEL_DIR.joinpath("climatology_reference.parquet").stat().st_size),**model_sizes})
    comparison["common_validation_records"]=len(common_ids)
    comparison["common_validation_acquisitions"]=common.target_acquisition_time.nunique()
    comparison=comparison.sort_values("validation_MAE_Celsius").reset_index(drop=True);comparison.insert(0,"validation_rank",np.arange(1,len(comparison)+1))
    comparison.to_csv(REPORT_DIR/"model_comparison.csv",index=False)
    skill=pd.DataFrame([metric_row(str(name),g) for name,g in common.groupby("model_name",sort=True)])
    skill["persistence_MAE_skill"]=np.nan;skill["climatology_MAE_skill"]=np.nan
    ref_metrics={r.model_name:r.MAE_Celsius for r in skill.itertuples(index=False)}
    p_mae=ref_metrics.get("persistence",np.nan);c_mae=ref_metrics.get("historical_climatology",np.nan)
    skill["persistence_MAE_skill"]=skill.MAE_Celsius.map(lambda x:1-x/p_mae if pd.notna(p_mae) and p_mae else np.nan)
    skill["climatology_MAE_skill"]=skill.MAE_Celsius.map(lambda x:1-x/c_mae if pd.notna(c_mae) and c_mae else np.nan)
    skill.to_csv(REPORT_DIR/"baseline_skill_metrics.csv",index=False)
    acq_bal=skill[["model_name","acquisitions","acquisition_balanced_MAE_Celsius","acquisition_balanced_RMSE_Celsius"]]
    acq_bal.to_csv(REPORT_DIR/"acquisition_balanced_metrics.csv",index=False)
    groups=_group_output(val_long)
    for key in ["horizon_metrics","region_metrics","acquisition_metrics"]:
        groups[key].to_csv(REPORT_DIR/(key.replace("_metrics","")+"_metrics.csv"),index=False)
    groups["month_metrics"].to_csv(REPORT_DIR/"month_metrics.csv",index=False);groups["season_metrics"].to_csv(REPORT_DIR/"season_metrics.csv",index=False)
    # Same grid-target records with all three horizons; exploratory cohort comparison only.
    cov=valmeta.groupby(["grid_id","target_acquisition_time"]).forecast_horizon_hours.nunique();common_grid=set(cov[cov.eq(3)].index)
    horizon_common=val_long[[tuple(v) in common_grid for v in zip(val_long.grid_id,val_long.target_acquisition_time)]]
    grouped_metrics(horizon_common,["model_name","forecast_horizon_hours"]).to_csv(REPORT_DIR/"common_horizon_metrics.csv",index=False)
    age_metrics=_age_diagnostics(val_long);age_metrics.to_csv(REPORT_DIR/"observation_age_metrics.csv",index=False)
    temp_metrics,temp_bins=_temp_diagnostics(val_long,train);temp_metrics.to_csv(REPORT_DIR/"temperature_range_metrics.csv",index=False)
    # Diagnostic error bundle for one chosen validation model; no model selection on test.
    best=str(comparison.sort_values("common_cohort_MAE_Celsius").iloc[0].model_name)
    overfit=train_metrics.merge(val_metrics,on="model_name",suffixes=("","_validation"))
    for col in ["MAE_Celsius","RMSE_Celsius","R2"]:
        train_col=f"train_{col}" if f"train_{col}" in overfit else col
        if train_col in overfit: overfit[f"validation_minus_train_{col}"]=overfit[col] - overfit[train_col] if col in overfit else np.nan
    overfit.to_csv(REPORT_DIR/"overfitting_underfitting_metrics.csv",index=False)
    train_metrics.to_csv(REPORT_DIR/"training_metrics.csv",index=False)
    model_sizes_file={}
    for name in ["linear_regression","random_forest","xgboost"]:
        model_sizes_file[name]=model_sizes[name]
    resource=resource_profile()
    runtime=pd.DataFrame([{"model_name":name,"training_runtime_seconds":runtimes[name],"model_size_bytes":comparison.loc[comparison.model_name.eq(name),"model_size_bytes"].iloc[0],"worker_limit":N_JOBS} for name in runtimes])
    runtime.to_csv(REPORT_DIR/"model_runtime_summary.csv",index=False)
    versions={p:im.version(p) for p in ["scikit-learn","xgboost","joblib","numpy","pandas","pyarrow"]}
    config={"dataset_version":"1.0.0","feature_configuration_name":"effective_13_features","features":EFFECTIVE_FEATURES,"target":TARGET,
        "train_rows":len(train),"validation_rows":len(valid),"train_acquisitions":int(trainmeta.target_acquisition_time.nunique()),"validation_acquisitions":int(valmeta.target_acquisition_time.nunique()),
        "split":"chronological 60/20/20 by target acquisition; train and validation only; test frozen",
        "random_state":SEED,"worker_limit":N_JOBS,"models":train_configurations,"runtime":resource,"package_versions":versions,
        "training_csv_sha256":sha256(ROOT/"data/final/splits/UGI_Train.csv"),"validation_csv_sha256":sha256(ROOT/"data/final/splits/UGI_Validation.csv"),
        "training_parquet_sha256":sha256(ROOT/"data/final/splits/UGI_Train.parquet"),"validation_parquet_sha256":sha256(ROOT/"data/final/splits/UGI_Validation.parquet"),
        "test_prediction_or_evaluation_performed":False,"test_rows_loaded_for_model_fit":False,"test_targets_used":False,
        "git_commit":None,"note":"Workspace is not a Git repository; no commit ID is available."}
    (MODEL_DIR/"training_configuration.yaml").write_text(yaml_dump(config),encoding="utf-8")
    (MODEL_DIR/"feature_allowlist.json").write_text(json.dumps({"original_13_features":CONFIGURATIONS["original_13_features"],"candidate_15_features":CONFIGURATIONS["candidate_15_features"],"effective_13_features":EFFECTIVE_FEATURES,"target":TARGET,"identifier_columns_excluded":["record_id","grid_id","region_id","region_name","latitude","longitude"],"excluded_constant":["forecast_precipitation"],"excluded_redundant":["weather_forecast_lead_hours"]},indent=2),encoding="utf-8")
    (MODEL_DIR/"reload_verification.json").write_text(json.dumps(reload_checks,indent=2),encoding="utf-8")
    ml_manifest={"dataset_version":"1.0.0","model_version":"ml_phase1_v1","status":"experimental; not production selected","created_at_utc":datetime.now(timezone.utc).isoformat(),
      "effective_features":EFFECTIVE_FEATURES,"target":TARGET,"training_rows":len(train),"training_acquisition_times":int(trainmeta.target_acquisition_time.nunique()),
      "validation_rows":len(valid),"validation_acquisition_times":int(valmeta.target_acquisition_time.nunique()),"validation_metrics":comparison.to_dict("records"),
      "models":{**reload_checks,"package_versions":versions,"hyperparameters":train_configurations,"training_csv_sha256":config["training_csv_sha256"],"validation_csv_sha256":config["validation_csv_sha256"],"preprocessing":{"linear_regression":"StandardScaler fit only on training rows"},"random_state":SEED,"worker_limit":N_JOBS,"test_evaluation_performed":False}}
    (MODEL_DIR/"model_manifest.json").write_text(json.dumps(ml_manifest,indent=2,default=str),encoding="utf-8")
    plot_files=_make_plots(comparison,train_metrics,val_long,groups,temp_metrics,age_metrics,importances,coefs,valmeta,best)
    reports=_write_reports(prefit,comparison,train_metrics,val_metrics,groups,skill,acq_bal,age_metrics,temp_metrics,temp_bins,train_configurations,runtimes,model_sizes_file,reload_checks,resource,best,len(common_ids),len(reference),len(history),cutoff,plot_files)
    return {"best_validation_model":best,"comparison":comparison.to_dict("records"),"common_validation_rows":len(common_ids),"reload_verification":reload_checks,"reports":reports,"test_evaluation_performed":False}


def yaml_dump(data:dict)->str:
    import yaml
    return yaml.safe_dump(data,sort_keys=False,allow_unicode=True)


def _write_reports(prefit,comparison,train_metrics,val_metrics,groups,skill,acq_bal,age_metrics,temp_metrics,temp_bins,configs,runtimes,sizes,reloads,resource,best,common_n,reference_n,history_n,cutoff,plots):
    def md_table(frame, cols=None):
        d=frame if cols is None else frame[[c for c in cols if c in frame.columns]]
        values=d.copy()
        for col in values.columns:
            if pd.api.types.is_float_dtype(values[col]): values[col]=values[col].map(lambda x:"" if pd.isna(x) else f"{x:.4f}")
            else: values[col]=values[col].map(lambda x:"" if pd.isna(x) else str(x))
        cols=[str(c) for c in values.columns]
        rows=values.astype(str).values.tolist()
        widths=[max([len(cols[i])]+[len(row[i]) for row in rows]) for i in range(len(cols))]
        line=lambda row:"| "+" | ".join(row[i].ljust(widths[i]) for i in range(len(cols)))+" |"
        return "\n".join([line(cols),"| "+" | ".join("-"*width for width in widths)+" |",*[line(row) for row in rows]])
    def report(name,title,body):
        path=REPORT_DIR/name
        path.write_text(f"# {title}\n\n{body.rstrip()}\n",encoding="utf-8")
        return path.relative_to(ROOT).as_posix()
    model_rows=comparison[comparison.model_name.isin(["linear_regression","random_forest","xgboost"])].copy()
    baselines=comparison[comparison.model_name.isin(["persistence","historical_climatology"])].copy()
    bestrow=comparison[comparison.model_name.eq(best)].iloc[0]
    disclaimer=("All model selection and reported performance use validation only. The held-out test partition was not loaded into model fitting, prediction, or metric calculations. Results are experimental and do not establish operational readiness.")
    reports=[]
    reports.append(report("baseline_model_report.md","Baseline methods and validation results",f"## Methods\n\n- Persistence carries the last available LST forward.\n- Historical climatology uses a fixed source-availability cutoff at {cutoff}; Landsat history is summarized by robust medians with a documented grid/region/global month/season fallback and minimum sample counts.\n- The fixed reference used {history_n:,} eligible collapsed historical grid-acquisitions and yielded {reference_n:,} level-specific reference rows. Missing references remain missing.\n\n## Validation metrics\n\n{md_table(baselines)}\n\n{disclaimer}"))
    for name,title in [("linear_regression","Linear regression"),("random_forest","Random forest"),("xgboost","XGBoost")]:
        row=comparison[comparison.model_name.eq(name)]
        config=configs[name]
        detail=f"## Configuration\n\n- Class: `{config['class']}`\n- Parameters: `{json.dumps(config['parameters'],sort_keys=True)}`\n- Runtime: {runtimes[name]:.2f} seconds; artifact size: {sizes[name]:,} bytes.\n- Validation reload equivalence: {json.dumps(reloads[name],default=str)}\n\n## Metrics\n\n{md_table(row)}\n\n## Interpretation\n\nValidation ranking is descriptive and based on held-out validation acquisitions. Feature importance or coefficients are associations within this fitted model, not causal effects.\n\n{disclaimer}"
        if name=="linear_regression": detail += "\n\nCoefficients in standardized and original units are saved in `models/ml_phase1_v1/linear_regression_coefficients.csv`."
        if name in ["random_forest","xgboost"]: detail += f"\n\nFeature importance is saved under `models/ml_phase1_v1/` and is not a causal explanation."
        reports.append(report(f"{name}_report.md",title,detail))
    reports.append(report("model_comparison_report.md","Model comparison",f"## Validation comparison\n\n{md_table(comparison)}\n\n## Shared validation cohort\n\nAll reported common-cohort skill comparisons use {common_n:,} records with predictions available from every method. Top validation model by common-cohort MAE: **{best}** (MAE {bestrow.common_cohort_MAE_Celsius:.4f} °C; acquisition-balanced MAE {bestrow.acquisition_balanced_MAE_Celsius:.4f} °C). This is a validation-only selection for this phase.\n\n## Baseline skill\n\n{md_table(skill)}\n\n## Acquisition-balanced metrics\n\n{md_table(acq_bal)}\n\n{disclaimer}"))
    group_txt="\n\n".join(f"### {key.replace('_',' ').title()}\n\n{md_table(groups[key])}" for key in ["horizon_metrics","region_metrics","month_metrics","season_metrics"])
    group_txt += "\n\n### Observation age groups\n\n"+md_table(age_metrics)+"\n\n### Training-defined target temperature groups\n\n"+md_table(temp_metrics)+f"\n\nTemperature thresholds: {json.dumps(temp_bins)}"
    reports.append(report("error_analysis_report.md","Validation error analysis",f"{group_txt}\n\nAge and temperature subgroup results are descriptive; sparse groups and acquisition composition can affect comparisons. Error is signed as predicted minus actual.\n\n{disclaimer}"))
    reports.append(report("precipitation_feature_audit.md","Precipitation feature audit", "The candidate forecast precipitation feature was a constant zero for all train and validation records at the selected target hours, so it was excluded from the effective feature set. The normalized archived ECMWF IFS data matched selected joined values exactly, and raw cached API samples confirmed the value and millimetre unit. Broader archive records contain nonzero values; the zero pattern is specific to selected valid-time joins. It may reflect clear-sky/daytime sampling, but the evidence does not establish a single cause. No fill or unit conversion was applied."))
    runtime_table=pd.DataFrame([{"method":k,"seconds":v,"artifact_bytes":sizes.get(k,0)} for k,v in runtimes.items()])
    reports.append(report("ml_phase1_completion_report.md","ML Phase 1 completion",f"## Scope completed\n\nInitial persistence and historical climatology baselines and Linear Regression, Random Forest, and XGBoost were trained/evaluated on the authorized train and validation partitions. No test predictions or metrics were produced. No tuning, deployment, hazard labels, backend/frontend/database work, or full retraining was performed.\n\n## Data and model setup\n\n- Training: 94,829 rows across 21 acquisitions; validation: 20,078 rows across 7 acquisitions.\n- Effective predictors: {', '.join(EFFECTIVE_FEATURES)}. The constant precipitation feature and exactly redundant lead feature were excluded; identifiers and coordinates were not used as predictors.\n- Models were fitted sequentially with one worker because available memory was constrained.\n- Random seed: {SEED}; resource snapshot: `{json.dumps(resource)}`.\n\n## Validation comparison\n\n{md_table(comparison)}\n\nSelected validation model: **{best}**. See detailed comparison and error reports.\n\n## Runtime\n\n{md_table(runtime_table)}\n\n## Artifacts\n\nPrediction CSVs are under `data/predictions/ml_phase1/`; fitted artifacts and manifests under `models/ml_phase1_v1/`; metrics and figures under `reports/ml_phase1/` and `reports/figures/ml_phase1/`. Figures generated: {len(plots)}.\n\n## Gate\n\nThe project stops after this approved ML Phase 1. The model outputs and quality report are ready for user review. Test-set prediction or evaluation and further modeling remain outside this phase.\n\n{disclaimer}"))
    reports.append(report("viva_ml_phase1_explanation.md","ML Phase 1 viva explanation",f"## What was predicted?\n\nThe target is future Landsat land-surface temperature in degrees Celsius for a grid cell.\n\n## What models were compared?\n\nPersistence and issue-time-safe historical climatology are reference baselines. Linear Regression provides a simple linear benchmark; Random Forest and XGBoost model nonlinear relationships.\n\n## How was leakage controlled?\n\nThe chronological train partition was used for fitting and training-only scaling. The validation partition was used for model comparison. The held-out test partition was not used for predictions or evaluation. The feature list excludes record identifiers and coordinates; the precipitation candidate was constant and the lead candidate exactly duplicated horizon plus a constant.\n\n## What do the metrics mean?\n\nMAE is average absolute error in °C; RMSE gives larger errors more influence; R² compares residual variance with target variance; bias is mean predicted minus actual temperature. Acquisition-balanced MAE gives each target acquisition equal weight. Skill is computed on a shared validation cohort against each baseline.\n\n## What is the main result?\n\nThe lowest common-cohort validation MAE in this initial comparison belongs to **{best}** ({bestrow.common_cohort_MAE_Celsius:.3f} °C). This is a preliminary validation result, not a test estimate or evidence of generalization to unseen periods.\n\n## What are key limitations?\n\nThere are seven validation acquisitions; data are spatially clustered and validation periods may differ from training. Satellite observation ages and clear-sky availability can shape the sample. Importance and coefficient values are not causal. No hyperparameter tuning was performed.\n\n## What happens next?\n\nReview the pilot/model quality report and decide whether a separately scoped next phase is appropriate. Test evaluation is not part of this completed phase."))
    return reports


if __name__=="__main__":
    print(json.dumps(run_ml_phase1(),indent=2,default=str))
