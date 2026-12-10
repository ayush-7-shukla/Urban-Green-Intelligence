"""Small manifest-driven Phase 2 inference interface for later front-end use."""
from __future__ import annotations
import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import xgboost as xgb
from src.final_dataset_preparation import ROOT
from src.ml.feature_transformations import FEATURE_CONFIGS,transform_features

MODEL_DIR=ROOT/"models/ml_phase2_v1"

def _manifest():
    p=MODEL_DIR/"model_manifest.json"
    if not p.exists(): raise FileNotFoundError(f"Phase 2 model manifest not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))

def load_forecasting_model(model_name:str):
    manifest=_manifest(); entry=manifest.get("models",{}).get(model_name)
    if not entry: raise ValueError(f"Unknown or unregistered Phase 2 model: {model_name}")
    path=ROOT/entry["artifact_path"]
    if model_name=="xgboost":
        model=xgb.XGBRegressor();model.load_model(path)
    else: model=joblib.load(path)
    return model,entry

def prepare_features(dataframe:pd.DataFrame,model_manifest:dict)->pd.DataFrame:
    required={"record_id"}
    if not required.issubset(dataframe.columns): raise ValueError("Inference input must contain stable record_id values")
    if dataframe.record_id.isna().any() or dataframe.record_id.duplicated().any(): raise ValueError("Inference record_id values must be non-null and unique")
    config=model_manifest.get("feature_configuration")
    X=transform_features(dataframe,config)
    expected=model_manifest.get("feature_names")
    if expected is None or list(X.columns)!=list(expected): raise ValueError("Inference feature order does not match the saved model manifest")
    return X

def predict_lst(dataframe:pd.DataFrame,model_name:str)->pd.DataFrame:
    model,entry=load_forecasting_model(model_name)
    X=prepare_features(dataframe,entry)
    pred=np.asarray(model.predict(X),dtype=float)
    if len(pred)!=len(dataframe) or not np.isfinite(pred).all(): raise ValueError("Model returned missing or non-finite LST predictions")
    return pd.DataFrame({"record_id":dataframe.record_id.to_numpy(),"predicted_LST_Celsius":pred,"model_name":model_name,"model_version":entry["model_version"]})
