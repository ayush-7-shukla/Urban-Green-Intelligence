"""Run the authorized Phase 2 optimization using train-only temporal CV."""
from __future__ import annotations
import gc, hashlib, importlib.metadata as im, json, os, re, subprocess, sys, time
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
import pandas as pd
import yaml
import joblib
import xgboost as xgb
from sklearn.base import clone
from threadpoolctl import threadpool_limits
from src.final_dataset_preparation import ROOT
from src.ml.feature_config import EFFECTIVE_FEATURES,TARGET
from src.ml.feature_transformations import FEATURE_CONFIGS,transform_features
from src.ml.sample_weighting import acquisition_weights
from src.ml.phase2_data import OUT as REPORT_DIR,META,SPLIT,load_train_and_folds,audit_inputs,sha256,_read_partition
from src.ml.phase2_baselines import run_internal_baselines
from src.ml.phase2_evaluation import aligned_prediction_table,score_predictions,diagnostic_groups
from src.ml.phase2_search import candidate_sets,_model,_fit,run_candidate_search,run_sensitivity_search,sensitivity_candidates,choose_best
from src.ml.evaluation import metric_row,add_skill_columns,grouped_metrics
from src.ml.phase2_reporting import make_figures,write_final_reports
from src.ml.demo_export import export_demo

MODEL_DIR=ROOT/"models/ml_phase2_v1";PRED_DIR=ROOT/"data/predictions/ml_phase2/validation";FIG_DIR=ROOT/"reports/figures/ml_phase2"
CONFIG_PATH=ROOT/"config/ml_phase2_config.yaml";SEED=42

def _hardware():
    import ctypes
    class M(ctypes.Structure):
        _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
    m=M();m.dwLength=ctypes.sizeof(m);ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return {"cpu_logical":os.cpu_count(),"ram_total_gb":m.ullTotalPhys/2**30,"ram_available_gb":m.ullAvailPhys/2**30,"ram_load_percent":m.dwMemoryLoad,"worker_limit":1}

def _write(path,text):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text.rstrip()+"\n",encoding="utf-8")

def _environment_report(hardware):
    packages={p:im.version(p) for p in ["numpy","pandas","scikit-learn","xgboost","matplotlib","joblib","pyarrow","pytest","earthengine-api"]}
    pip=subprocess.run([sys.executable,"-m","pip","check"],capture_output=True,text=True)
    details={"python":sys.version,"executable":sys.executable,"prefix":sys.prefix,"project_venv":str(ROOT/".venv"),"is_project_venv":Path(sys.prefix).resolve()==(ROOT/".venv").resolve(),"pip_check_returncode":pip.returncode,"pip_check_output":(pip.stdout+pip.stderr).strip(),"packages":packages,"hardware":hardware,"execution":"CPU, sequential, one worker; no external service/GPU"}
    if not details["is_project_venv"]: raise RuntimeError("Phase 2 must run from the existing project .venv")
    if pip.returncode!=0: raise RuntimeError("Project venv pip check failed")
    _write(REPORT_DIR/"environment_report.md",f"# Phase 2 environment\n\n- Interpreter: `{sys.executable}` ({sys.version.split()[0]}).\n- Project venv: PASS.\n- `pip check`: PASS (no broken requirements).\n- Packages: `{json.dumps(packages,sort_keys=True)}`.\n- Hardware at start: `{json.dumps(hardware)}`.\n- Execution: CPU only; one worker, sequential family/candidate/fold execution.\n- The earlier protobuf conflicts were observed only in the unrelated global Python environment; no global package changes are part of this Phase 2 run.\n")
    return details

def _write_prefit(checks,folds,fold_frame,hardware):
    REPORT_DIR.mkdir(parents=True,exist_ok=True)
    (REPORT_DIR/"temporal_fold_manifest.csv").write_text(fold_frame.to_csv(index=False),encoding="utf-8")
    b=fold_frame
    fold_table=b[["fold_id","training_rows","validation_rows","purged_acquisitions","purged_rows","temporal_clearance_hours","leakage_check_pass"]].to_markdown(index=False) if "tabulate" in sys.modules else b[["fold_id","training_rows","validation_rows","purged_acquisitions","purged_rows","temporal_clearance_hours","leakage_check_pass"]].to_string(index=False)
    text=f"""# Phase 2 pre-fit audit

## Input and integrity checks

- Dataset version: {checks['dataset_version']}; all {checks['checksums_verified']} manifest-listed files passed streaming SHA-256 checks.
- Train/validation rows: {checks['train_rows']:,}/{checks['validation_rows']:,}; acquisitions: {checks['train_acquisitions']}/{checks['validation_acquisitions']}.
- Required development features and labels have no null or infinite values; record IDs and forecasting keys are unique; horizons and issue-to-target intervals match 24/48/72 hours.
- Train/validation target-acquisition groups are disjoint and chronological. The external boundary has {checks['train_validation_label_clearance_hours_at_24h_assumption']:.2f} hours of label-availability clearance under the primary +24 h assumption.
- Label-only clearance sensitivity: {json.dumps(checks['train_validation_label_clearance_sensitivity_hours'])} hours at 24/48/72 h. Stricter values are not full predictor-availability reconstructions.
- Test lock: PASS. Test files were only streamed for manifest SHA-256; no test rows, feature values, target values or distributions were parsed. No test prediction or evaluation code path exists.
- Phase 1 feature audits reconfirmed: selected-time precipitation all zero; forecast lead exactly horizon+11. The Phase 1 F13 allowlist is preserved.
- Start resources: `{json.dumps(hardware)}`.

## Rolling-origin folds

Boundaries follow the requested acquisition-index windows, with whole acquisitions retained and then availability-purged if needed. Training labels must have estimated availability no later than the earliest issue time in each validation block.

{fold_table}

Detailed UTC acquisition lists and clearance times are in `temporal_fold_manifest.csv`. Fold 3 is the tightest at {float(b.temporal_clearance_hours.min()):.2f} hours under the primary assumption. The 48/72-hour fold sensitivity subtracts the additional label delay only; predictors are not reconstructed.
"""
    _write(REPORT_DIR/"prefit_audit_report.md",text)
    _write(REPORT_DIR/"temporal_fold_report.md",f"# Temporal fold report\n\nExpanding-window folds are grouped by full target acquisition and all horizons. Availability is checked acquisition-wise using the maximum target-label generation+24 h estimate among records in each training acquisition. Folds with ineligible groups purge the entire acquisition. No later acquisition labels enter earlier folds.\n\n{fold_table}\n\nThe tightest fold clearance is {float(b.temporal_clearance_hours.min()):.2f} h under the approved 24 h estimate. Label-only sensitivity at 48 h and 72 h is respectively {float(b.temporal_clearance_hours.min()-24):.2f} h and {float(b.temporal_clearance_hours.min()-48):.2f} h; this does not reconstruct input availability. Fold acquisition dates, purges, latest train label availability and earliest validation issue are recorded in the manifest CSV.")
    f13=FEATURE_CONFIGS["F13"];f14=FEATURE_CONFIGS["F14"]
    _write(REPORT_DIR/"feature_configuration_report.md",f"# Feature configuration\n\nF13 preserves the Phase 1 13-feature allowlist: `{f13}`. F14 replaces the verified target-local month integer by `month_sin` and `month_cos`, computed as sin/cos(2π month/12), yielding 14 predictors: `{f14}`. IDs, coordinates, timestamps, target-derived information, forecast precipitation and redundant weather lead remain excluded. Transformation code is shared by training and inference and tested for deterministic order and values. Month encoding selection uses internal OOF scores only; external validation is accessed after configurations are frozen. W0 is ordinary row-weighted training. W1 uses 1/count(acquisition) weights normalized to mean one within each training fold; scaler fitting is unweighted and estimator fitting uses the weights.")

def _as_markdown_table(df):
    if not len(df):return "(no rows)"
    d=df.copy()
    for c in d.columns:
        if pd.api.types.is_float_dtype(d[c]):d[c]=d[c].map(lambda x:"" if pd.isna(x) else f"{x:.4f}")
        else:d[c]=d[c].map(lambda x:"" if pd.isna(x) else str(x))
    cols=list(d.columns);rows=d.astype(str).values.tolist();w=[max([len(str(cols[i]))]+[len(r[i]) for r in rows]) for i in range(len(cols))]
    line=lambda r:"| "+" | ".join(r[i].ljust(w[i]) for i in range(len(w)))+" |"
    return "\n".join([line(cols),"| "+" | ".join("-"*x for x in w)+" |",*[line(r) for r in rows]])

def _group_training_metadata(train_meta,available,validation_meta):
    cutoff=pd.to_datetime(validation_meta.forecast_issue_time,utc=True).min()
    t=train_meta[["record_id","target_acquisition_time"]].merge(available,on="record_id",validate="one_to_one")
    t.target_acquisition_time=pd.to_datetime(t.target_acquisition_time,utc=True);t.target_label_available_at_estimated=pd.to_datetime(t.target_label_available_at_estimated,utc=True)
    by=t.groupby("target_acquisition_time").target_label_available_at_estimated.max()
    eligible=by[by<=cutoff].index
    purged=by[by>cutoff].index
    eligible_ids=set(t[t.target_acquisition_time.isin(eligible)].record_id)
    return eligible_ids,cutoff,[pd.Timestamp(x) for x in purged]

def _save_json(path,data):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2,default=str),encoding="utf-8")

def _model_path(name):
    return MODEL_DIR/("xgboost.json" if name=="xgboost" else f"{name}.joblib")

def _load_model(name,path):
    if name=="xgboost":
        model=xgb.XGBRegressor();model.load_model(path);return model
    return joblib.load(path)

def _feature_importance(name,model,feature_names):
    if name in ["linear_regression","ridge_regression"]:
        reg=model.named_steps["regressor"]
        scaler=model.named_steps["scaler"]
        return pd.DataFrame({"model_name":name,"feature":feature_names,"importance_type":"standardized_coefficient","importance":reg.coef_})
    if name=="random_forest":
        return pd.DataFrame({"model_name":name,"feature":feature_names,"importance_type":"impurity_importance","importance":model.feature_importances_})
    score=model.get_booster().get_score(importance_type="gain")
    booster_names=model.get_booster().feature_names or []
    rows=[]
    for i,feature in enumerate(feature_names):
        rows.append({"model_name":name,"feature":feature,"importance_type":"gain","importance":float(score.get(feature,score.get(f"f{i}",0.0))),"booster_feature_name":(booster_names[i] if len(booster_names)>i else f"f{i}")})
    return pd.DataFrame(rows)

def _read_phase1_baseline(name,valid,metadata):
    filename={"persistence":"persistence_validation_predictions.csv","historical_climatology":"climatology_validation_predictions.csv"}[name]
    p=ROOT/"data/predictions/ml_phase1/validation"/filename
    frame=pd.read_csv(p,usecols=["record_id","actual_LST_Celsius","predicted_LST_Celsius"])
    if frame.record_id.duplicated().any() or set(frame.record_id)!=set(valid.record_id): raise ValueError(f"Phase 1 {name} baseline cohort mismatch")
    observed=valid.set_index("record_id").loc[frame.record_id,"target_LST_Celsius"].to_numpy(float)
    if not np.allclose(observed,frame.actual_LST_Celsius.to_numpy(float),rtol=0,atol=1e-12): raise ValueError(f"Phase 1 {name} actual-target mapping mismatch")
    return aligned_prediction_table(valid,metadata,frame[["record_id","predicted_LST_Celsius"]],name,version="ml_phase1_baseline")

def _final_fit_and_predictions(selected,train,train_meta,train_avail,valid,valid_meta,cutoff,eligible_ids,checks):
    MODEL_DIR.mkdir(parents=True,exist_ok=True);PRED_DIR.mkdir(parents=True,exist_ok=True)
    registry_path=MODEL_DIR/"model_registry.json"
    registry=json.loads(registry_path.read_text()) if registry_path.exists() else {"models":{}}
    alltrain=train.merge(train_meta[["record_id","target_acquisition_time"]],on="record_id",validate="one_to_one")
    alltrain=alltrain[alltrain.record_id.isin(eligible_ids)].copy().set_index("record_id",drop=False)
    val=valid.set_index("record_id",drop=False)
    vmeta=valid_meta.copy()
    actual=valid[["record_id",TARGET]].copy()
    val_preds=[];train_metrics=[];val_metrics=[];importances=[];runtimes={};reloads={};train_oof_like=[]
    for name,entry in selected.items():
        c={"family":name,"feature":entry["feature_configuration"],"weight":entry["weight_configuration"],"params":entry["hyperparameters"]}
        model_file=_model_path(name); xgb_joblib=MODEL_DIR/"xgboost.joblib"
        config_hash=hashlib.sha256(json.dumps(c,sort_keys=True).encode()).hexdigest()
        saved=registry.get("models",{}).get(name,{})
        xgb_ok=(name!="xgboost" or (xgb_joblib.exists() and sha256(xgb_joblib)==saved.get("joblib_sha256")))
        force_refit=os.getenv("UGI_FORCE_REFIT_PHASE2","0")=="1"
        if not force_refit and saved.get("configuration_sha256")==config_hash and model_file.exists() and sha256(model_file)==saved.get("artifact_sha256") and xgb_ok:
            model=_load_model(name,model_file);runtime=0.;reuse=True
        else:
            if _hardware()["ram_available_gb"]<.25: raise MemoryError("Available RAM fell below 0.25 GB before final fitting")
            Xtr=transform_features(alltrain,c["feature"]);ytr=alltrain[TARGET].to_numpy(dtype=float);w=acquisition_weights(alltrain.target_acquisition_time,c["weight"])
            model=_model(c);started=time.perf_counter();_fit(model,c,Xtr,ytr,w);runtime=time.perf_counter()-started;reuse=False
            if name=="xgboost":
                model.save_model(model_file);joblib.dump(model,xgb_joblib,compress=0)
            else:joblib.dump(model,model_file,compress=0)
        Xval=transform_features(val,c["feature"]);val_prediction=np.asarray(model.predict(Xval),dtype=float)
        # Reload every serialized representation and compare the entire validation matrix.
        reload_model=_load_model(name,model_file);reload_prediction=np.asarray(reload_model.predict(Xval),dtype=float)
        delta=float(np.max(np.abs(reload_prediction-val_prediction))) if len(val_prediction) else 0.
        if not np.allclose(reload_prediction,val_prediction,rtol=1e-8,atol=1e-8): raise ValueError(f"{name} saved model reload predictions differ")
        if name=="xgboost":
            job_model=joblib.load(xgb_joblib);job_pred=np.asarray(job_model.predict(Xval),dtype=float)
            if not np.allclose(job_pred,val_prediction,rtol=1e-8,atol=1e-8): raise ValueError("XGBoost joblib reload differs")
        Xtrain=transform_features(alltrain,c["feature"]);train_prediction=np.asarray(model.predict(Xtrain),dtype=float)
        train_predframe=pd.DataFrame({"record_id":Xtrain.index.to_numpy(),"predicted_LST_Celsius":train_prediction})
        trmet=alltrain.reset_index(drop=True)[["record_id",TARGET,"target_acquisition_time"]].rename(columns={TARGET:"actual_LST_Celsius"}).merge(train_predframe,on="record_id",validate="one_to_one")
        tm=metric_row(name,trmet);tm={"model_name":name,**{f"train_{k}":v for k,v in tm.items() if k!="model_name"}};train_metrics.append(tm)
        predframe=pd.DataFrame({"record_id":Xval.index.to_numpy(),"predicted_LST_Celsius":val_prediction})
        aligned=aligned_prediction_table(valid,valid_meta,predframe,name)
        val_preds.append(aligned);val_metrics.append(metric_row(name,aligned))
        imp=_feature_importance(name,model,list(Xval.columns));importances.append(imp)
        newentry={"model_name":name,"model_version":"ml_phase2_v1","artifact_path":model_file.relative_to(ROOT).as_posix(),"artifact_sha256":sha256(model_file),"model_size_bytes":model_file.stat().st_size,
          "configuration_sha256":config_hash,"feature_configuration":c["feature"],"feature_names":list(Xval.columns),"weight_configuration":c["weight"],"hyperparameters":c["params"],"training_rows":len(alltrain),"training_acquisitions":int(alltrain.target_acquisition_time.nunique()),"dataset_version":"1.0.0","reload_prediction_match":True,"max_reload_delta":delta,"training_runtime_seconds":runtime,"resumed_saved_model":reuse}
        newentry["dataset_manifest_sha256"]=checks["dataset_manifest_sha256"]
        newentry["training_split_sha256"]=checks["train_split_sha256"]
        newentry["internal_oof_acquisition_balanced_MAE_Celsius"]=entry["oof_acquisition_balanced_MAE_Celsius"]
        if name=="xgboost":newentry["joblib_artifact_path"]=xgb_joblib.relative_to(ROOT).as_posix();newentry["joblib_sha256"]=sha256(xgb_joblib);newentry["model_size_bytes"]+=xgb_joblib.stat().st_size
        registry.setdefault("models",{})[name]=newentry;_save_json(registry_path,registry)
        reloads[name]={"match":True,"max_absolute_delta":delta,"checked_validation_rows":len(Xval)}
        runtimes[name]=runtime
        del reload_model,model,Xtrain,Xval
        if not reuse: del Xtr,ytr,w
        gc.collect()
    predictions=pd.concat(val_preds,ignore_index=True,sort=False)
    return predictions,pd.DataFrame(train_metrics),pd.DataFrame(val_metrics),pd.concat(importances,ignore_index=True),runtimes,reloads,registry

def run_ml_phase2():
    start=time.perf_counter();REPORT_DIR.mkdir(parents=True,exist_ok=True);MODEL_DIR.mkdir(parents=True,exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR",str(REPORT_DIR/".mplconfig"))
    config=yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"));hardware=_hardware();env=_environment_report(hardware)
    print("Phase 2 preflight: checking datasets and manifest",flush=True)
    checks,_,_=audit_inputs()
    train,train_meta,folds,train_avail=load_train_and_folds()
    fold_manifest=__import__("src.ml.temporal_cv",fromlist=["fold_manifest_frame"]).fold_manifest_frame(folds)
    # Full external validation metadata is used only for cutoff/chronology until every search selection is frozen.
    valid_meta=pd.read_csv(META/"UGI_Validation_Metadata.csv",usecols=["record_id","grid_id","region_id","region_name","latitude","longitude","forecast_issue_time","target_time","target_acquisition_time","forecast_horizon_hours"])
    _write_prefit(checks,folds,fold_manifest,hardware)
    print("Phase 2: generating fold-specific internal baselines",flush=True)
    baseline_cv,baseline_preds=run_internal_baselines(train,train_meta,folds)
    baseline_cv.to_csv(REPORT_DIR/"internal_baseline_fold_metrics.csv",index=False)
    _save_json(REPORT_DIR/"pre_search_selection_rule.json",config["selection"])
    print("Phase 2: running sequential temporal-CV search (4 LR, 24 Ridge, 8 RF, 15 XGBoost primary candidates)",flush=True)
    search_started=time.perf_counter();primary=run_candidate_search(train,train_meta,folds,config,"primary")
    summary=pd.read_csv(REPORT_DIR/"cross_validation_summary.csv") if (REPORT_DIR/"cross_validation_summary.csv").exists() else primary
    selected={}
    for family in ["linear_regression","ridge_regression","random_forest","xgboost"]:
        fam=summary[summary.model_family.eq(family)]
        best=choose_best(fam,float(config["selection"]["tie_tolerance_Celsius"]))
        selected[family]={"experiment_id":best.experiment_id,"feature_configuration":best.feature_configuration,"weight_configuration":best.weight_configuration,
          "hyperparameters":json.loads(best.hyperparameters_json),"oof_acquisition_balanced_MAE_Celsius":float(best.acquisition_balanced_MAE_oof_Celsius),"selection_stage":best.stage}
    # Test feature and acquisition weighting only at the chosen tree complexity, a staged comparison.
    for family in ["random_forest","xgboost"]:
        remaining=max(.1,float(config["tuning_budget_minutes"])-(time.perf_counter()-search_started)/60)
        cfg={**config,"tuning_budget_minutes":remaining}
        sens=sensitivity_candidates(family,selected[family]["hyperparameters"])
        print(f"Phase 2: {family} F/W sensitivity checks, remaining tuning budget {remaining:.1f} min",flush=True)
        run_sensitivity_search(train,train_meta,folds,cfg,sens,f"{family}_feature_weight_sensitivity")
        summary=pd.read_csv(REPORT_DIR/"cross_validation_summary.csv")
        best=choose_best(summary[summary.model_family.eq(family)],float(config["selection"]["tie_tolerance_Celsius"]))
        selected[family]={"experiment_id":best.experiment_id,"feature_configuration":best.feature_configuration,"weight_configuration":best.weight_configuration,
          "hyperparameters":json.loads(best.hyperparameters_json),"oof_acquisition_balanced_MAE_Celsius":float(best.acquisition_balanced_MAE_oof_Celsius),"selection_stage":best.stage}
    selected_info={"selection_metric":config["selection"]["primary_metric"],"tie_rule":config["selection"],"external_validation_used_for_selection":False,
      "frozen_before_external_validation":True,"models":selected,"fold_count":len(folds)}
    _save_json(MODEL_DIR/"selected_configurations.json",selected_info);_save_json(REPORT_DIR/"selected_configurations.json",selected_info)
    baseline_summary=[]
    for name,g in baseline_cv.groupby("model_name"):
        baseline_summary.append({"experiment_id":f"BASELINE-{name}","stage":"internal_baseline","model_family":"baseline","feature_configuration":"none","weight_configuration":"none","hyperparameters_json":"{}","acquisition_balanced_MAE_oof_Celsius":float(g.acquisition_balanced_MAE_Celsius.mean()),"mean_fold_MAE_Celsius":float(g.MAE_Celsius.mean()),"mean_fold_RMSE_Celsius":float(g.RMSE_Celsius.mean()),"mean_fold_R2":float(g.R2.mean()),"mean_fold_bias_Celsius":float(g.bias_pred_minus_actual_Celsius.mean()),"status":"completed"})
    acqcv=pd.concat([pd.DataFrame(baseline_summary),pd.read_csv(REPORT_DIR/"cross_validation_summary.csv")],ignore_index=True,sort=False)
    acqcv.to_csv(REPORT_DIR/"cross_validation_summary.csv",index=False)
    # Selected ML demonstration is chosen from internal OOF performance only.
    best_ml=min(selected,key=lambda k:selected[k]["oof_acquisition_balanced_MAE_Celsius"])
    valid_issue_min=pd.to_datetime(valid_meta.forecast_issue_time,utc=True).min()
    eligible_ids,purge_cutoff,purged_acqs=_group_training_metadata(train_meta,train_avail,valid_meta)
    all_train_ids=set(train.record_id);final_purged=all_train_ids-eligible_ids
    if not eligible_ids:raise ValueError("No training rows eligible at external validation issue cutoff")
    eligible_acq=set(train_meta[train_meta.record_id.isin(eligible_ids)].target_acquisition_time)
    sensitivity=[]
    avail=train_meta[["record_id","target_acquisition_time"]].merge(train_avail,on="record_id",validate="one_to_one")
    avail.target_acquisition_time=pd.to_datetime(avail.target_acquisition_time,utc=True);avail.target_label_available_at_estimated=pd.to_datetime(avail.target_label_available_at_estimated,utc=True)
    for hours,extra in [(24,0),(48,24),(72,48)]:
        by=avail.groupby("target_acquisition_time").target_label_available_at_estimated.max()+pd.Timedelta(hours=extra)
        ok=by[by<=valid_issue_min].index
        ids=set(avail[avail.target_acquisition_time.isin(ok)].record_id)
        sensitivity.append({"assumed_satellite_generation_buffer_hours":hours,"eligible_train_rows":len(ids),"eligible_train_acquisitions":len(ok),"purged_rows":len(all_train_ids-ids),"label_clearance_only":True,"predictor_availability_reconstructed":False})
    pd.DataFrame(sensitivity).to_csv(REPORT_DIR/"external_train_label_availability_sensitivity.csv",index=False)
    pd.DataFrame({"purged_acquisition_time":purged_acqs}).to_csv(REPORT_DIR/"final_training_purged_acquisitions.csv",index=False)
    print(f"Phase 2: configurations frozen. Final fit uses {len(eligible_ids):,} eligible training rows; validation evaluation starts now.",flush=True)
    valid,validmeta=_read_partition("Validation")
    # Frozen selected models train on the eligible original training portion and use external validation once.
    selected_predictions,train_metrics,val_model_metrics,importance,runtimes,reloads,registry=_final_fit_and_predictions(selected,train,train_meta,train_avail,valid,validmeta,purge_cutoff,eligible_ids,checks)
    (MODEL_DIR/"selected_configurations.json").write_text(json.dumps(selected_info,indent=2,default=str),encoding="utf-8")
    train_metrics.to_csv(REPORT_DIR/"training_metrics.csv",index=False)
    importance.to_csv(MODEL_DIR/"feature_importance.csv",index=False);importance.to_csv(REPORT_DIR/"feature_importance.csv",index=False)
    # Reuse Phase 1 baselines only after verifying exact record and target alignment.
    pred_frames=[selected_predictions]
    pred_frames.append(_read_phase1_baseline("persistence",valid,validmeta));pred_frames.append(_read_phase1_baseline("historical_climatology",valid,validmeta))
    all_preds=pd.concat(pred_frames,ignore_index=True,sort=False)
    required_models=set(selected)|{"persistence","historical_climatology"}
    if set(all_preds.model_name.unique())!=required_models:raise ValueError("Phase 2 validation prediction model set incomplete")
    if all_preds.duplicated(["model_name","record_id"]).any():raise ValueError("Validation prediction keys are not unique")
    cohort_ids=set.intersection(*[set(g.record_id) for _,g in all_preds.groupby("model_name")])
    if len(cohort_ids)!=len(valid):raise ValueError("Validation methods do not share the complete expected cohort")
    all_preds.to_csv(PRED_DIR/"UGI_All_Model_Validation_Predictions_Long.csv",index=False,float_format="%.15g")
    for name,g in all_preds.groupby("model_name",sort=True):g.to_csv(PRED_DIR/f"{name}_validation_predictions.csv",index=False,float_format="%.15g")
    comp=score_predictions(all_preds)
    common=all_preds[all_preds.record_id.isin(cohort_ids)].copy();comp=add_skill_columns(comp,common)
    comp.to_csv(REPORT_DIR/"model_comparison.csv",index=False)
    val_model_metrics.to_csv(REPORT_DIR/"validation_metrics.csv",index=False)
    phase1=pd.read_csv(ROOT/"reports/ml_phase1/validation_metrics.csv")
    p1train=pd.read_csv(ROOT/"reports/ml_phase1/training_metrics.csv")
    phase2=comp.set_index("model_name")
    compare=[]
    for name in ["linear_regression","ridge_regression","random_forest","xgboost","persistence","historical_climatology"]:
        old=phase1[phase1.model_name.eq(name)]
        new=phase2.loc[name]
        oldmae=float(old.MAE_Celsius.iloc[0]) if len(old) else np.nan
        newmae=float(new.MAE_Celsius)
        compare.append({"model_name":name,"phase1_MAE_Celsius":oldmae,"phase2_MAE_Celsius":newmae,"absolute_MAE_improvement_Celsius":oldmae-newmae if np.isfinite(oldmae) else np.nan,
          "percentage_MAE_improvement":(oldmae-newmae)/oldmae*100 if np.isfinite(oldmae) and oldmae else np.nan,"phase2_RMSE_Celsius":float(new.RMSE_Celsius),"phase2_R2":float(new.R2),
          "phase1_RMSE_Celsius":float(old.RMSE_Celsius.iloc[0]) if len(old) else np.nan,"phase1_R2":float(old.R2.iloc[0]) if len(old) else np.nan,
          "phase2_bias_Celsius":float(new.bias_pred_minus_actual_Celsius),"phase2_acquisition_balanced_MAE_Celsius":float(new.acquisition_balanced_MAE_Celsius),"climatology_skill":float(new.climatology_skill)})
    phase12=pd.DataFrame(compare);phase12.to_csv(REPORT_DIR/"phase1_vs_phase2_comparison.csv",index=False)
    comp[["model_name","acquisitions","acquisition_balanced_MAE_Celsius","acquisition_balanced_RMSE_Celsius"]].to_csv(REPORT_DIR/"acquisition_balanced_metrics.csv",index=False)
    # Reuse Phase 1 full-training diagnostic quantiles exactly (deterministically recomputed from unchanged train labels).
    q=train[TARGET].quantile([.33,.67,.90]);thresholds={"p33":float(q.loc[.33]),"p67":float(q.loc[.67]),"p90":float(q.loc[.90])}
    phase1_error=(ROOT/"reports/ml_phase1/error_analysis_report.md").read_text(encoding="utf-8")
    match=re.search(r"Temperature thresholds:\s*(\{.*\})",phase1_error)
    if not match: raise ValueError("Could not verify the original Phase 1 temperature diagnostic thresholds")
    old_thresholds=json.loads(match.group(1))
    if not np.allclose([thresholds["p33"],thresholds["p67"],thresholds["p90"]],[old_thresholds["training_p33_C"],old_thresholds["training_p67_C"],old_thresholds["training_p90_C"]],rtol=0,atol=1e-12):
        raise ValueError("Recomputed full-training temperature thresholds differ from Phase 1; stop and investigate")
    diagnostic,with_bins=diagnostic_groups(all_preds,thresholds)
    for k,v in diagnostic.items():v.to_csv(REPORT_DIR/f"{k}.csv",index=False)
    # All horizons on identical grid-target acquisitions.
    vm=validmeta.groupby(["grid_id","target_acquisition_time"]).forecast_horizon_hours.nunique();common_grid=set(vm[vm.eq(3)].index)
    mask=[(r.grid_id,r.target_acquisition_time) in common_grid for r in all_preds.itertuples()]
    grouped_metrics(all_preds.loc[mask], ["model_name","forecast_horizon_hours"]).to_csv(REPORT_DIR/"common_horizon_metrics.csv",index=False)
    # Baseline skill uses the shared complete cohort.
    skill=add_skill_columns(comp,common);skill.to_csv(REPORT_DIR/"baseline_skill_metrics.csv",index=False)
    # Direct Phase 1/2 generalization gaps and ratios.
    overfit=[]
    for name in ["linear_regression","random_forest","xgboost"]:
        p1tr=p1train[p1train.model_name.eq(name)];p1va=phase1[phase1.model_name.eq(name)];p2tr=train_metrics[train_metrics.model_name.eq(name)];p2va=comp[comp.model_name.eq(name)]
        for phase,tr,va in [("phase1",p1tr,p1va),("phase2",p2tr,p2va)]:
            if not len(tr) or not len(va):continue
            tramae=float(tr.iloc[0]["train_MAE_Celsius"])
            vmae=float(va.iloc[0]["MAE_Celsius"])
            trr2=next((c for c in tr.columns if c.startswith("train_R2")),None)
            vr2="R2" if "R2" in va.columns else None
            overfit.append({"model_name":name,"phase":phase,"training_MAE_Celsius":tramae,"validation_MAE_Celsius":vmae,"absolute_MAE_gap_Celsius":vmae-tramae,"validation_to_training_MAE_ratio":vmae/tramae if tramae else np.nan,
              "training_R2":float(tr.iloc[0][trr2]) if trr2 else np.nan,"validation_R2":float(va.iloc[0][vr2]) if vr2 else np.nan})
    over=pd.DataFrame(overfit);over.to_csv(REPORT_DIR/"overfitting_metrics.csv",index=False)
    # Write model metrics, manifest and checksums after validation evaluation is complete.
    runtime=[]
    for n,v in runtimes.items():
        e=registry["models"][n];runtime.append({"model_name":n,"training_runtime_seconds":v,"model_size_bytes":e["model_size_bytes"],"resumed_saved_model":e["resumed_saved_model"],"worker_limit":1})
    pd.DataFrame(runtime).to_csv(REPORT_DIR/"model_runtime_summary.csv",index=False)
    selected_model_manifest={"model_version":"ml_phase2_v1","dataset_version":"1.0.0","created_at_utc":datetime.now(timezone.utc).isoformat(),
      "status":"experimental; not production selected","training_date_utc":datetime.now(timezone.utc).date().isoformat(),"dataset_manifest_sha256":checks["dataset_manifest_sha256"],
      "train_split_sha256":checks["train_split_sha256"],"validation_split_sha256":checks["validation_split_sha256"],"test_split_sha256_verified_only":checks["test_split_sha256"],
      "python":sys.version,"packages":{p:im.version(p) for p in ["numpy","pandas","scikit-learn","xgboost","joblib","pyarrow"]},"dataset_checksums_verified":checks["checksums_verified"],
      "training_rows":len(eligible_ids),"training_acquisitions":len(eligible_acq),"validation_rows":len(valid),"validation_acquisitions":validmeta.target_acquisition_time.nunique(),
      "features_excluded":["forecast_precipitation","weather_forecast_lead_hours","record_id","grid_id","region_id","region_name","latitude","longitude","timestamps","target_LST_Celsius"],
      "validation_metrics":comp.to_dict("records"),"models":registry["models"],"test_predictions_or_metrics_performed":False,"test_data_parsed":False,
      "limitations":["21 training acquisitions, seven external validation acquisitions","clear-sky Landsat labels","spatial rows are not independent time samples","seasonal distribution shift","estimated +24 h satellite availability","weather is coarse resolution","no final test evaluation","not operational daily forecasts"]}
    _save_json(MODEL_DIR/"model_manifest.json",selected_model_manifest)
    _save_json(MODEL_DIR/"feature_allowlist.json",{"F13":FEATURE_CONFIGS["F13"],"F14":FEATURE_CONFIGS["F14"],"transform_source":"src/ml/feature_transformations.py","excluded_columns":selected_model_manifest["features_excluded"]})
    training_config={"config":config,"selected_configurations":selected,"dataset_checksums_verified":checks["checksums_verified"],"training_rows":len(eligible_ids),"purged_training_acquisitions":[str(x) for x in purged_acqs],"training_runtime_seconds":runtimes,"cpu_workers":1,"test_lock":config["test_lock"]}
    (MODEL_DIR/"training_configuration.yaml").write_text(yaml.safe_dump(training_config,sort_keys=False),encoding="utf-8")
    _save_json(MODEL_DIR/"model_registry.json",registry)
    # Output files needed by frontend development; predictions are archived validation cases.
    demo=ROOT/"data/demo/ml_phase2";demo.mkdir(parents=True,exist_ok=True)
    comp.to_csv(demo/"dashboard_model_comparison.csv",index=False);diagnostic["region_metrics"].to_csv(demo/"dashboard_region_metrics.csv",index=False);diagnostic["horizon_metrics"].to_csv(demo/"dashboard_horizon_metrics.csv",index=False);importance.to_csv(demo/"dashboard_feature_importance.csv",index=False)
    all_preds.to_parquet(demo/"dashboard_validation_predictions.parquet",index=False)
    date_info=[]
    for date,g in validmeta.groupby("target_acquisition_time",sort=True):date_info.append({"target_acquisition_time":str(date),"record_count":len(g),"grid_count":int(g.grid_id.nunique()),"regions":sorted(g.region_name.unique()),"horizons":sorted(map(int,g.forecast_horizon_hours.unique()))})
    _save_json(demo/"dashboard_available_dates.json",{"forecast_type":"archived validation forecasts, not live predictions","dates":date_info})
    _save_json(demo/"dashboard_model_metrics.json",{"metrics":comp.to_dict("records"),"coverage_rows":len(cohort_ids),"validation_acquisitions":validmeta.target_acquisition_time.nunique()})
    # Reproducible model recommendation is based on internal OOF only; external validation is reported, not used to select.
    front=best_ml
    light=min(selected,key=lambda n:int(registry["models"][n]["model_size_bytes"]))
    rec=f"""# Frontend model recommendation\n\n- **Best overall forecasting method on the external validation cohort:** {comp.sort_values('MAE_Celsius').iloc[0].model_name}. This is a descriptive validation result; climatology is allowed to remain strongest.\n- **Best experimental ML model:** {best_ml}, selected using internal rolling-origin acquisition-balanced MAE before external validation was accessed. Its external validation MAE is {float(comp[comp.model_name.eq(best_ml)].MAE_Celsius.iloc[0]):.3f} °C.\n- **Recommended ML demonstration model:** {front}, chosen by the frozen internal selection rule, not by external validation.\n- **Lightest saved Phase 2 ML model:** {light} ({registry['models'][light]['model_size_bytes']:,} bytes).\n\nFrontend-ready offline artifacts are in `data/demo/ml_phase2/`. Inference is via `src/ml/inference.py`. Demonstration predictions are archived validation forecasts, not live future forecasts. Geometry assets were inspected separately; no new GEE export was started. Coverage varies by acquisition and does not imply valid data for all 2,400 cells.\n"""
    _write(REPORT_DIR/"frontend_model_recommendation.md",rec)
    figures=make_figures(comp,phase12,train_metrics,importance,diagnostic,with_bins,summary)
    export_demo(valid,validmeta,all_preds,comp,diagnostic["region_metrics"],diagnostic["horizon_metrics"],importance,best_ml)
    write_final_reports(checks,fold_manifest,selected,selected_info,comp,phase12,train_metrics,over,importance,diagnostic,thresholds,selected_model_manifest,runtimes,baseline_cv,env,best_ml,light,purge_cutoff,purged_acqs,validmeta,hardware,time.perf_counter()-start,figures)
    result={"status":"complete","elapsed_seconds":round(time.perf_counter()-start,2),"selected_ml_model_by_internal_oof":best_ml,"best_overall_validation_method":str(comp.sort_values("MAE_Celsius").iloc[0].model_name),"training_rows":len(eligible_ids),"validation_rows":len(valid),"folds":len(folds),"test_evaluation_performed":False,"reload_checks":reloads}
    _save_json(REPORT_DIR/"run_summary.json",result);print(json.dumps(result,indent=2,default=str),flush=True)
    return result

if __name__=="__main__":run_ml_phase2()
