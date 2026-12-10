from __future__ import annotations
import math
from datetime import date, datetime
from typing import Any
import numpy as np
import pandas as pd


def json_safe(value: Any):
    if isinstance(value, dict): return {str(k): json_safe(v) for k,v in value.items()}
    if isinstance(value, (list,tuple)): return [json_safe(v) for v in value]
    if value is None: return None
    if isinstance(value, (pd.Timestamp,datetime,date)): return value.isoformat()
    if isinstance(value, np.generic): return json_safe(value.item())
    if pd.isna(value) if not isinstance(value,(dict,list,tuple)) else False: return None
    if isinstance(value,float) and not math.isfinite(value): return None
    return value


def envelope(data, metadata=None):
    return {"status":"success","data":json_safe(data),"metadata":json_safe(metadata or {})}
