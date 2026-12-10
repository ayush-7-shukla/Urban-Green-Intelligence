"""Experimental model storage, metadata and reload/prediction reproducibility."""
from __future__ import annotations
import hashlib, json
from pathlib import Path
from typing import Any
import joblib
import numpy as np
import xgboost as xgb
from src.final_dataset_preparation import ROOT

MODEL_DIR=ROOT/"models/ml_phase1_v1"

def sha256(path:Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()

def save_joblib(model:Any, name:str, X_probe, expected:np.ndarray)->dict:
    MODEL_DIR.mkdir(parents=True,exist_ok=True); path=MODEL_DIR/f"{name}.joblib"
    joblib.dump(model,path,compress=0)
    loaded=joblib.load(path); actual=np.asarray(loaded.predict(X_probe),dtype=float)
    ok=bool(np.allclose(actual,expected,rtol=1e-10,atol=1e-10,equal_nan=True))
    if not ok: raise ValueError(f"Reloaded {name} prediction differs from in-memory prediction")
    return {"file_path":path.relative_to(ROOT).as_posix(),"sha256":sha256(path),"size_bytes":path.stat().st_size,
            "reload_prediction_match":ok,"max_absolute_reload_delta":float(np.nanmax(np.abs(actual-expected)))}

def save_xgboost(model:xgb.XGBRegressor, X_probe, expected:np.ndarray)->dict:
    MODEL_DIR.mkdir(parents=True,exist_ok=True)
    joblib_path=MODEL_DIR/"xgboost.joblib"; native_path=MODEL_DIR/"xgboost.json"
    joblib.dump(model,joblib_path,compress=0); model.save_model(native_path)
    loaded=joblib.load(joblib_path); pred=np.asarray(loaded.predict(X_probe),dtype=float)
    if not np.allclose(pred,expected,rtol=1e-10,atol=1e-10): raise ValueError("Reloaded XGBoost joblib differs")
    native=xgb.XGBRegressor(); native.load_model(native_path); native_pred=np.asarray(native.predict(X_probe),dtype=float)
    if not np.allclose(native_pred,expected,rtol=1e-8,atol=1e-8): raise ValueError("Native XGBoost reload differs")
    return {"joblib":{"file_path":joblib_path.relative_to(ROOT).as_posix(),"sha256":sha256(joblib_path),"size_bytes":joblib_path.stat().st_size,"reload_prediction_match":True,"max_absolute_reload_delta":float(np.max(np.abs(pred-expected)))},
            "native":{"file_path":native_path.relative_to(ROOT).as_posix(),"sha256":sha256(native_path),"size_bytes":native_path.stat().st_size,"reload_prediction_match":True,"max_absolute_reload_delta":float(np.max(np.abs(native_pred-expected)))} }
