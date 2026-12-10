"""Versioned inference-safe F13/F14 predictor transformations."""
from __future__ import annotations
import numpy as np
import pandas as pd
from src.ml.feature_config import EFFECTIVE_FEATURES

F13_FEATURES = list(EFFECTIVE_FEATURES)
if "month" not in F13_FEATURES: raise ValueError("F13 must contain the verified month feature")
pos=F13_FEATURES.index("month")
F14_FEATURES=F13_FEATURES[:pos]+["month_sin","month_cos"]+F13_FEATURES[pos+1:]
FEATURE_CONFIGS={"F13":F13_FEATURES,"F14":F14_FEATURES}

def transform_features(frame: pd.DataFrame, feature_config: str) -> pd.DataFrame:
    if feature_config not in FEATURE_CONFIGS:
        raise ValueError(f"Unknown feature configuration: {feature_config}")
    missing=[c for c in F13_FEATURES if c not in frame.columns]
    if missing: raise ValueError(f"Missing required source predictors: {missing}")
    out=frame.copy()
    if feature_config=="F14":
        month=pd.to_numeric(out["month"],errors="coerce").to_numpy(dtype=float)
        if not np.isfinite(month).all() or np.any(month<1) or np.any(month>12) or np.any(month!=np.floor(month)):
            raise ValueError("month must contain finite integer values from 1 through 12")
        angle=2*np.pi*month/12.0
        out["month_sin"]=np.sin(angle); out["month_cos"]=np.cos(angle)
    cols=FEATURE_CONFIGS[feature_config]
    values=out[cols].apply(pd.to_numeric,errors="coerce")
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise ValueError("Predictors contain missing or infinite values")
    return values.astype(float)
