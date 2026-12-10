"""Resumable, sequential, rolling-origin optimization for ML Phase 2."""
from __future__ import annotations
import gc, hashlib, json, time
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.ensemble import RandomForestRegressor
import xgboost as xgb
from threadpoolctl import threadpool_limits
from src.final_dataset_preparation import ROOT
from src.ml.evaluation import metric_row
from src.ml.feature_transformations import FEATURE_CONFIGS, transform_features
from src.ml.sample_weighting import acquisition_weights

OUT=ROOT/"reports/ml_phase2"
SEED=42
def _id(family,feat,weight,params):
    payload=json.dumps({"family":family,"feature":feat,"weight":weight,"params":params},sort_keys=True,separators=(",",":"))
    return f"{family.upper()}-{hashlib.sha1(payload.encode()).hexdigest()[:10]}"

def candidate_sets():
    lr=[{"family":"linear_regression","feature":f,"weight":w,"params":{}} for f in ["F13","F14"] for w in ["W0","W1"]]
    ridge=[{"family":"ridge_regression","feature":f,"weight":w,"params":{"alpha":a}} for a in [.01,.1,1.,10.,100.,1000.] for f in ["F13","F14"] for w in ["W0","W1"]]
    rf_params=[
      {"n_estimators":100,"max_depth":3,"min_samples_split":50,"min_samples_leaf":50,"max_features":.75},
      {"n_estimators":200,"max_depth":3,"min_samples_split":100,"min_samples_leaf":100,"max_features":.5},
      {"n_estimators":100,"max_depth":5,"min_samples_split":20,"min_samples_leaf":20,"max_features":.75},
      {"n_estimators":200,"max_depth":5,"min_samples_split":50,"min_samples_leaf":50,"max_features":1.0},
      {"n_estimators":100,"max_depth":8,"min_samples_split":100,"min_samples_leaf":50,"max_features":.5},
      {"n_estimators":200,"max_depth":8,"min_samples_split":100,"min_samples_leaf":100,"max_features":.75},
      {"n_estimators":100,"max_depth":5,"min_samples_split":100,"min_samples_leaf":100,"max_features":1.0},
      {"n_estimators":200,"max_depth":15,"min_samples_split":5,"min_samples_leaf":3,"max_features":1.0,"phase1_reference":True},
    ]
    rf=[{"family":"random_forest","feature":"F13","weight":"W0","params":p} for p in rf_params]
    xgb_params=[
      {"n_estimators":300,"max_depth":5,"learning_rate":.05,"reg_lambda":1,"reg_alpha":0,"min_child_weight":1,"subsample":.8,"colsample_bytree":.8,"phase1_reference":True},
      {"n_estimators":100,"max_depth":1,"learning_rate":.05,"reg_lambda":10,"reg_alpha":0,"min_child_weight":10,"subsample":.8,"colsample_bytree":.8},
      {"n_estimators":100,"max_depth":2,"learning_rate":.05,"reg_lambda":10,"reg_alpha":.1,"min_child_weight":10,"subsample":.8,"colsample_bytree":.8},
      {"n_estimators":200,"max_depth":2,"learning_rate":.03,"reg_lambda":20,"reg_alpha":1,"min_child_weight":25,"subsample":.8,"colsample_bytree":.8},
      {"n_estimators":200,"max_depth":3,"learning_rate":.03,"reg_lambda":10,"reg_alpha":1,"min_child_weight":10,"subsample":.8,"colsample_bytree":.8},
      {"n_estimators":100,"max_depth":3,"learning_rate":.1,"reg_lambda":5,"reg_alpha":0,"min_child_weight":5,"subsample":.6,"colsample_bytree":.7},
      {"n_estimators":200,"max_depth":3,"learning_rate":.05,"reg_lambda":20,"reg_alpha":.1,"min_child_weight":25,"subsample":1.,"colsample_bytree":.7},
      {"n_estimators":300,"max_depth":2,"learning_rate":.05,"reg_lambda":5,"reg_alpha":1,"min_child_weight":25,"subsample":.6,"colsample_bytree":1.},
      {"n_estimators":200,"max_depth":4,"learning_rate":.03,"reg_lambda":20,"reg_alpha":1,"min_child_weight":25,"subsample":.8,"colsample_bytree":.7},
      {"n_estimators":100,"max_depth":4,"learning_rate":.05,"reg_lambda":10,"reg_alpha":.1,"min_child_weight":10,"subsample":1.,"colsample_bytree":.8},
      {"n_estimators":300,"max_depth":3,"learning_rate":.1,"reg_lambda":10,"reg_alpha":1,"min_child_weight":10,"subsample":.8,"colsample_bytree":1.},
      {"n_estimators":300,"max_depth":4,"learning_rate":.03,"reg_lambda":5,"reg_alpha":.1,"min_child_weight":25,"subsample":.6,"colsample_bytree":.8},
      {"n_estimators":200,"max_depth":1,"learning_rate":.1,"reg_lambda":1,"reg_alpha":0,"min_child_weight":5,"subsample":1.,"colsample_bytree":1.},
      {"n_estimators":300,"max_depth":3,"learning_rate":.03,"reg_lambda":20,"reg_alpha":1,"min_child_weight":25,"subsample":.8,"colsample_bytree":.8},
      {"n_estimators":50,"max_depth":2,"learning_rate":.1,"reg_lambda":5,"reg_alpha":0,"min_child_weight":5,"subsample":.6,"colsample_bytree":.7},
    ]
    xgbc=[{"family":"xgboost","feature":"F13","weight":"W0","params":p} for p in xgb_params]
    return {"linear_regression":lr,"ridge_regression":ridge,"random_forest":rf,"xgboost":xgbc}

def _model(c):
    fam,p=c["family"],c["params"]
    if fam=="linear_regression": return Pipeline([("scaler",StandardScaler()),("regressor",LinearRegression())])
    if fam=="ridge_regression": return Pipeline([("scaler",StandardScaler()),("regressor",Ridge(alpha=p["alpha"]))])
    if fam=="random_forest": return RandomForestRegressor(n_estimators=p["n_estimators"],max_depth=p["max_depth"],min_samples_split=p["min_samples_split"],min_samples_leaf=p["min_samples_leaf"],max_features=p["max_features"],random_state=SEED,n_jobs=1)
    return xgb.XGBRegressor(objective="reg:squarederror",tree_method="hist",device="cpu",n_jobs=1,random_state=SEED,verbosity=0,
       **{k:v for k,v in p.items() if k!="phase1_reference"})

def _fit(model,c,X,y,w):
    with threadpool_limits(limits=1):
        if c["family"] in ["linear_regression","ridge_regression"]:
            model.fit(X,y,regressor__sample_weight=(w if c["weight"]=="W1" else None))
        else: model.fit(X,y,sample_weight=(w if c["weight"]=="W1" else None))

def _free_ram_gb():
    import ctypes
    class M(ctypes.Structure):
        _fields_=[("dwLength",ctypes.c_ulong),("dwMemoryLoad",ctypes.c_ulong),("ullTotalPhys",ctypes.c_ulonglong),("ullAvailPhys",ctypes.c_ulonglong),("ullTotalPageFile",ctypes.c_ulonglong),("ullAvailPageFile",ctypes.c_ulonglong),("ullTotalVirtual",ctypes.c_ulonglong),("ullAvailVirtual",ctypes.c_ulonglong),("ullAvailExtendedVirtual",ctypes.c_ulonglong)]
    m=M();m.dwLength=ctypes.sizeof(m);ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m));return m.ullAvailPhys/2**30

def _metric_with_extreme(name,actual,pred,acq,p90):
    frame=pd.DataFrame({"actual_LST_Celsius":np.asarray(actual,dtype=float),"predicted_LST_Celsius":np.asarray(pred,dtype=float),"target_acquisition_time":pd.to_datetime(acq,utc=True)})
    m=metric_row(name,frame)
    mask=frame.actual_LST_Celsius.ge(p90)
    m.update({"extreme_threshold_fold_train_p90_C":float(p90),"extreme_rows":int(mask.sum()),"extreme_acquisitions":int(frame.loc[mask,"target_acquisition_time"].nunique()),
      "extreme_MAE_Celsius":float((frame.loc[mask,"predicted_LST_Celsius"]-frame.loc[mask,"actual_LST_Celsius"]).abs().mean()) if mask.any() else np.nan,
      "extreme_bias_Celsius":float((frame.loc[mask,"predicted_LST_Celsius"]-frame.loc[mask,"actual_LST_Celsius"]).mean()) if mask.any() else np.nan})
    return m,frame

def _fold_lookup(train,folds):
    joined=train.copy()
    return joined.set_index("record_id",drop=False),folds

def _read_done(path):
    if not path.exists(): return set(),[]
    d=pd.read_csv(path)
    latest={}
    for row in d.to_dict("records"): latest[(str(row["experiment_id"]),str(row["fold_id"]))]=row
    rows=list(latest.values())
    return {(str(r["experiment_id"]),str(r["fold_id"])) for r in rows if r["status"]=="completed"},rows

def run_candidate_search(train,meta,folds,config,stage_name="primary"):
    OUT.mkdir(parents=True,exist_ok=True)
    fold_path=OUT/"cross_validation_fold_metrics.csv"; summary_path=OUT/"cross_validation_summary.csv"; search_path=OUT/"hyperparameter_search_results.csv"
    done,fold_rows=_read_done(fold_path)
    meta_small=meta[["record_id","target_acquisition_time"]].copy(); meta_small.target_acquisition_time=pd.to_datetime(meta_small.target_acquisition_time,utc=True)
    data=train.merge(meta_small,on="record_id",validate="one_to_one").set_index("record_id",drop=False)
    elapsed0=time.perf_counter(); budget=float(config.get("tuning_budget_minutes",90))*60
    summaries=[]
    for family,candidates in candidate_sets().items():
      for c in candidates:
        c={**c,"stage":stage_name}; exp=_id(c["family"],c["feature"],c["weight"],c["params"])
        print(f"CV {stage_name}: {exp} {c['family']} {c['feature']} {c['weight']} params={c['params']}",flush=True)
        exp_rows=[]; pred_parts=[]; status="completed"; reason=""
        for fold in folds:
          fk=(exp,fold["fold_id"])
          if fk in done:
            old=next(row for row in fold_rows if (str(row["experiment_id"]),str(row["fold_id"]))==fk)
            exp_rows.append(old); continue
          if time.perf_counter()-elapsed0>=budget:
            status="skipped";reason=f"90-minute soft tuning budget reached before {fold['fold_id']}";break
          if _free_ram_gb()<float(config.get("memory",{}).get("minimum_free_ram_gb_before_fit",.25)):
            status="skipped";reason="free RAM fell below the configured pre-fit threshold";break
          tr=va=Xtr=Xva=ytr=yva=w=model=prediction=None
          tr=data.loc[fold["train_record_ids"]]; va=data.loc[fold["validation_record_ids"]]
          Xtr=transform_features(tr,c["feature"]); Xva=transform_features(va,c["feature"])
          ytr=tr.target_LST_Celsius.to_numpy(dtype=float); yva=va.target_LST_Celsius.to_numpy(dtype=float)
          w=acquisition_weights(tr.target_acquisition_time,c["weight"])
          model=_model(c); started=time.perf_counter()
          try:
            _fit(model,c,Xtr,ytr,w); prediction=np.asarray(model.predict(Xva),dtype=float)
            if len(prediction)!=len(va) or not np.isfinite(prediction).all(): raise ValueError("Invalid fold prediction output")
            p90=float(np.quantile(ytr,.90)); met,pr=_metric_with_extreme(exp,yva,prediction,va.target_acquisition_time.to_numpy(),p90)
            row={"experiment_id":exp,"stage":stage_name,"model_family":c["family"],"feature_configuration":c["feature"],"weight_configuration":c["weight"],"hyperparameters_json":json.dumps(c["params"],sort_keys=True),"fold_id":fold["fold_id"],**met,"runtime_seconds":time.perf_counter()-started,"status":"completed","failure_or_skip_reason":""}
            # Save after every fold so interrupted searches resume without repeating completed work.
            pd.DataFrame([row]).to_csv(fold_path,mode="a",header=not fold_path.exists(),index=False)
            done.add(fk);fold_rows.append(row);exp_rows.append(row);pr.insert(0,"experiment_id",exp);pr.insert(1,"fold_id",fold["fold_id"]);pred_parts.append(pr)
          except Exception as e:
            row={"experiment_id":exp,"stage":stage_name,"model_family":c["family"],"feature_configuration":c["feature"],"weight_configuration":c["weight"],"hyperparameters_json":json.dumps(c["params"],sort_keys=True),"fold_id":fold["fold_id"],"runtime_seconds":time.perf_counter()-started,"status":"failed","failure_or_skip_reason":f"{type(e).__name__}: {e}"}
            pd.DataFrame([row]).to_csv(fold_path,mode="a",header=not fold_path.exists(),index=False);fold_rows.append(row);exp_rows.append(row);status="failed";reason=row["failure_or_skip_reason"];break
          finally:
            model=tr=va=Xtr=Xva=ytr=yva=w=prediction=None
            gc.collect()
        successful=[r for r in exp_rows if r.get("status")=="completed"]
        if status=="completed" and len(successful)==len(folds):
            per_fold=pd.DataFrame(successful)
            agg={"acquisition_balanced_MAE_oof_Celsius":float(per_fold.acquisition_balanced_MAE_Celsius.mean()),
                 "mean_fold_MAE_Celsius":float(per_fold.MAE_Celsius.mean()),"mean_fold_RMSE_Celsius":float(per_fold.RMSE_Celsius.mean()),
                 "mean_fold_R2":float(per_fold.R2.mean()),"mean_fold_bias_Celsius":float(per_fold.bias_pred_minus_actual_Celsius.mean()),
                 "mean_fold_extreme_MAE_Celsius":float(per_fold.extreme_MAE_Celsius.mean()),"mean_fold_extreme_bias_Celsius":float(per_fold.extreme_bias_Celsius.mean()),
                 "validation_acquisitions_oof":int(per_fold.acquisitions.sum()),"runtime_seconds":float(per_fold.runtime_seconds.sum())}
        else: agg={"acquisition_balanced_MAE_oof_Celsius":np.nan,"mean_fold_MAE_Celsius":np.nan,"mean_fold_RMSE_Celsius":np.nan,"mean_fold_R2":np.nan,"mean_fold_bias_Celsius":np.nan,"mean_fold_extreme_MAE_Celsius":np.nan,"mean_fold_extreme_bias_Celsius":np.nan,"validation_acquisitions_oof":int(sum(r.get("acquisitions",0) for r in successful)),"runtime_seconds":float(sum(r.get("runtime_seconds",0) for r in successful))}
        result={"experiment_id":exp,"stage":stage_name,"model_family":c["family"],"feature_configuration":c["feature"],"weight_configuration":c["weight"],"hyperparameters_json":json.dumps(c["params"],sort_keys=True),**agg,"status":status,"failure_or_skip_reason":reason}
        summaries.append(result)
        # Incremental summary checkpoint; each candidate can be resumed independently.
        prev=pd.read_csv(summary_path) if summary_path.exists() else pd.DataFrame()
        if len(prev): prev=prev[prev.experiment_id.ne(exp)]
        pd.concat([prev,pd.DataFrame([result])],ignore_index=True).to_csv(summary_path,index=False)
        prevs=pd.read_csv(search_path) if search_path.exists() else pd.DataFrame()
        if len(prevs): prevs=prevs[prevs.experiment_id.ne(exp)]
        pd.concat([prevs,pd.DataFrame([result])],ignore_index=True).to_csv(search_path,index=False)
    return pd.DataFrame(summaries)

def sensitivity_candidates(family,best_params):
    return [{"family":family,"feature":f,"weight":w,"params":dict(best_params)} for f,w in [("F14","W0"),("F13","W1"),("F14","W1")]]

def run_sensitivity_search(train,meta,folds,config, candidates,stage_name):
    # Same incremental/resumable engine used for the primary candidate sets.
    original=candidate_sets
    try:
        globals()["candidate_sets"]=lambda:{stage_name:candidates}
        return run_candidate_search(train,meta,folds,config,stage_name)
    finally: globals()["candidate_sets"]=original

def choose_best(summary:pd.DataFrame,tolerance_c:float=.02)->pd.Series:
    ok=summary[(summary.status=="completed")&summary.acquisition_balanced_MAE_oof_Celsius.notna()].copy()
    if ok.empty: raise ValueError("No completed candidate available for selection")
    minimum=ok.acquisition_balanced_MAE_oof_Celsius.min()
    tied=ok[ok.acquisition_balanced_MAE_oof_Celsius.le(minimum+tolerance_c)].copy()
    def complexity(r):
        try: p=json.loads(r.hyperparameters_json)
        except Exception: p={}
        return (0 if r.feature_configuration=="F13" else 1,0 if r.weight_configuration=="W0" else 1,
          p.get("n_estimators",0),p.get("max_depth",0),-p.get("min_samples_leaf",0),-p.get("min_samples_split",0),
          -p.get("reg_lambda",0),-p.get("reg_alpha",0),-p.get("alpha",0),json.dumps(p,sort_keys=True))
    tied["_complexity"]=tied.apply(complexity,axis=1)
    return tied.sort_values(["_complexity","acquisition_balanced_MAE_oof_Celsius"],kind="stable").iloc[0]
