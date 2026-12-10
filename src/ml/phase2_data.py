"""Phase 2 input loading, integrity audit, and test-set lock safeguards."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from src.final_dataset_preparation import ROOT
from src.ml.feature_config import EFFECTIVE_FEATURES, CANDIDATE_15, TARGET
from src.ml.temporal_cv import build_rolling_folds, fold_manifest_frame

OUT=ROOT/"reports/ml_phase2"
SPLIT=ROOT/"data/final/splits"
META=ROOT/"data/final/metadata"
MASTER=ROOT/"data/final/forecasting/UGI_Forecasting_Master_60Day.parquet"
META_COLUMNS=["record_id","grid_id","region_id","region_name","latitude","longitude","forecast_issue_time","target_time","target_acquisition_time","target_LST_Celsius","forecast_horizon_hours","target_label_available_at_estimated","temporal_split"]

def sha256(path:Path)->str:
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def _manifest_check()->dict:
    manifest=json.loads((ROOT/"data/final/DATASET_MANIFEST.json").read_text(encoding="utf-8"))
    if manifest.get("dataset_version")!="1.0.0": raise ValueError("Unexpected final dataset version")
    if manifest.get("feature_allowlist",{}).get("target")!=TARGET or set(manifest.get("feature_allowlist",{}).get("enhanced_15",[]))!=set(CANDIDATE_15):
        raise ValueError("Dataset manifest feature allowlist or target differs from source configuration")
    checked=[]; mismatches=[]; expected_hashes={}
    for entry in manifest["files"]:
        path=ROOT/entry["file_path"]
        if not path.exists(): mismatches.append({"path":entry["file_path"],"reason":"missing"}); continue
        actual=sha256(path)
        expected_hashes[entry["file_path"]]=entry["sha256"]
        if actual!=entry["sha256"]: mismatches.append({"path":entry["file_path"],"reason":"sha256_mismatch"})
        checked.append(entry["file_path"])
    if mismatches: raise ValueError(f"Manifest checksum audit failed for {len(mismatches)} paths")
    return {"dataset_version":manifest["dataset_version"],"manifest_files":len(manifest["files"]),"checksums_verified":len(checked),"mismatches":mismatches,
            "train_split_sha256":expected_hashes.get("data/final/splits/UGI_Train.parquet"),"validation_split_sha256":expected_hashes.get("data/final/splits/UGI_Validation.parquet"),
            "test_split_sha256":expected_hashes.get("data/final/splits/UGI_Test.parquet"),"dataset_manifest_sha256":sha256(ROOT/"data/final/DATASET_MANIFEST.json"),
            "test_partition_values_parsed":False,"test_partition_integrity":"streaming SHA-256 only"}

def _read_partition(name:str):
    if name not in {"Train","Validation"}:
        raise PermissionError("Phase 2 test lock permits only Train and Validation partitions")
    Xy=pd.read_parquet(SPLIT/f"UGI_{name}.parquet")
    meta=pd.read_csv(META/f"UGI_{name}_Metadata.csv",usecols=[c for c in META_COLUMNS if c!="target_label_available_at_estimated" and c!="temporal_split"])
    if "target_LST_Celsius" not in meta: raise ValueError(f"{name} metadata lacks target")
    if Xy.record_id.duplicated().any() or meta.record_id.duplicated().any(): raise ValueError(f"{name} record_id is not unique")
    joined=Xy.merge(meta,on="record_id",how="inner",suffixes=("","_meta"),validate="one_to_one")
    if len(joined)!=len(Xy) or len(joined)!=len(meta): raise ValueError(f"{name} feature/metadata record sets differ")
    if not np.allclose(joined[TARGET],joined["target_LST_Celsius_meta"],rtol=0,atol=1e-12): raise ValueError(f"{name} target mapping mismatch")
    return Xy,meta

def load_train_and_folds():
    train,train_meta=_read_partition("Train")
    # Read only training label-availability metadata. The Arrow filter excludes
    # validation and test rows; no test target or test feature is selected.
    avail=(ds.dataset(MASTER,format="parquet").to_table(columns=["record_id","target_label_available_at_estimated"],
          filter=ds.field("temporal_split")=="train").to_pandas())
    if avail.record_id.duplicated().any() or len(avail)!=len(train_meta): raise ValueError("Training label-availability join is not one-to-one")
    fold_meta=train_meta[["record_id","target_acquisition_time","forecast_issue_time"]].merge(avail,on="record_id",how="left",validate="one_to_one")
    if fold_meta.target_label_available_at_estimated.isna().any(): raise ValueError("Training rows missing estimated label availability")
    folds=build_rolling_folds(fold_meta)
    return train,train_meta,folds,avail

def audit_inputs()->tuple[dict,pd.DataFrame,pd.DataFrame]:
    OUT.mkdir(parents=True,exist_ok=True)
    checks=_manifest_check()
    train,train_meta=_read_partition("Train")
    valid,valid_meta=_read_partition("Validation")
    required=set(EFFECTIVE_FEATURES+[TARGET,"record_id"])
    for name,d in [("Train",train),("Validation",valid)]:
        if not required.issubset(d.columns): raise ValueError(f"{name} schema missing {sorted(required-set(d.columns))}")
        vals=d[EFFECTIVE_FEATURES+[TARGET]].to_numpy(dtype=float)
        if not np.isfinite(vals).all(): raise ValueError(f"{name} contains null or infinite model values")
        if not set(pd.to_numeric(d.forecast_horizon_hours).unique()).issubset({24,48,72}): raise ValueError(f"{name} has unexpected horizons")
    for name,meta in [("Train",train_meta),("Validation",valid_meta)]:
        meta["forecast_issue_time"]=pd.to_datetime(meta.forecast_issue_time,utc=True,errors="coerce")
        meta["target_time"]=pd.to_datetime(meta.target_time,utc=True,errors="coerce")
        meta["target_acquisition_time"]=pd.to_datetime(meta.target_acquisition_time,utc=True,errors="coerce")
        if meta[["forecast_issue_time","target_time","target_acquisition_time"]].isna().any().any(): raise ValueError(f"{name} temporal metadata invalid")
        delta=(meta.target_time-meta.forecast_issue_time).dt.total_seconds()/3600
        if not np.allclose(delta,meta.forecast_horizon_hours,atol=1e-8): raise ValueError(f"{name} horizon/issue/target mismatch")
        if meta[["grid_id","region_name"]].isna().any().any(): raise ValueError(f"{name} spatial metadata missing")
        if (meta.groupby("target_acquisition_time").region_name.nunique()>6).any(): raise ValueError(f"{name} unexpected region keying")
    train_acqs=set(train_meta.target_acquisition_time); val_acqs=set(valid_meta.target_acquisition_time)
    if train_acqs&val_acqs or max(train_acqs)>=min(val_acqs): raise ValueError("Train/validation acquisition split is not chronological and disjoint")
    if train_meta.duplicated(["grid_id","forecast_issue_time","target_acquisition_time","forecast_horizon_hours"]).any(): raise ValueError("Duplicate train forecasting keys")
    if valid_meta.duplicated(["grid_id","forecast_issue_time","target_acquisition_time","forecast_horizon_hours"]).any(): raise ValueError("Duplicate validation forecasting keys")
    precip_zero=bool(pd.to_numeric(train.forecast_precipitation).eq(0).all() and pd.to_numeric(valid.forecast_precipitation).eq(0).all())
    redundant=bool(((pd.to_numeric(train.weather_forecast_lead_hours)-pd.to_numeric(train.forecast_horizon_hours))==11).all() and ((pd.to_numeric(valid.weather_forecast_lead_hours)-pd.to_numeric(valid.forecast_horizon_hours))==11).all())
    if not precip_zero or not redundant: raise ValueError("Phase 1 feature audit assumptions changed; review feature allowlist")
    train_avail=(ds.dataset(MASTER,format="parquet").to_table(columns=["record_id","target_label_available_at_estimated"],filter=ds.field("temporal_split")=="train").to_pandas())
    train_avail.target_label_available_at_estimated=pd.to_datetime(train_avail.target_label_available_at_estimated,utc=True,errors="coerce")
    train_avail=train_meta[["record_id"]].merge(train_avail,on="record_id",validate="one_to_one")
    validation_issue_min=valid_meta.forecast_issue_time.min()
    latest_train_available=train_avail.target_label_available_at_estimated.max()
    clearance_24=(validation_issue_min-latest_train_available).total_seconds()/3600
    checks.update({"train_rows":len(train),"validation_rows":len(valid),"train_acquisitions":len(train_acqs),"validation_acquisitions":len(val_acqs),
      "train_feature_columns":list(train.columns),"validation_feature_columns":list(valid.columns),"train_missing_or_infinite":0,"validation_missing_or_infinite":0,
      "train_validation_acquisition_overlap":0,"train_latest_target_acquisition":str(max(train_acqs)),"validation_earliest_target_acquisition":str(min(val_acqs)),
      "train_validation_label_clearance_hours_at_24h_assumption":clearance_24,
      "train_validation_label_clearance_sensitivity_hours":{"24h":clearance_24,"48h":clearance_24-24,"72h":clearance_24-48},
      "earliest_validation_issue_time":str(validation_issue_min),"latest_training_label_available_at":str(latest_train_available),
      "forecast_horizons":[24,48,72],"forecast_interval_check":"PASS","forecast_precipitation_constant_zero":"PASS","weather_lead_redundancy":"PASS"})
    (OUT/"prefit_audit.json").write_text(json.dumps(checks,indent=2,default=str),encoding="utf-8")
    return checks,train,train_meta
