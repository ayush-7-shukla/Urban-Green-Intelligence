"""Training-only acquisition-balanced sample weights."""
from __future__ import annotations
import numpy as np
import pandas as pd

def acquisition_weights(acquisition_ids, mode: str="W0") -> np.ndarray:
    ids=pd.Series(acquisition_ids).reset_index(drop=True)
    if ids.isna().any(): raise ValueError("Acquisition IDs must be present to form sample weights")
    if mode=="W0": return np.ones(len(ids),dtype=float)
    if mode!="W1": raise ValueError(f"Unknown weight configuration: {mode}")
    counts=ids.map(ids.value_counts()).to_numpy(dtype=float)
    weights=1.0/counts
    weights/=weights.mean()
    if not np.isclose(weights.mean(),1.0,rtol=0,atol=1e-12): raise AssertionError("Weights failed mean-one normalization")
    totals=pd.DataFrame({"acq":ids,"w":weights}).groupby("acq").w.sum().to_numpy()
    if not np.allclose(totals,totals.mean(),rtol=1e-10,atol=1e-10): raise AssertionError("W1 does not balance acquisition totals")
    return weights
