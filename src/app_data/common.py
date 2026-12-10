"""Shared paths and atomic local artifact helpers for application data preparation."""
from __future__ import annotations
import hashlib, json, os, tempfile, math
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "data" / "app" / "v1"
REPORTS = ROOT / "reports" / "app_phase1a"
GEOMETRY = APP / "geometry"
FORECASTING = APP / "forecasting"
VEGETATION = APP / "vegetation"
HISTORICAL = APP / "historical"
MODELS = APP / "models"
OVERVIEW = APP / "overview"
CHARTS = APP / "charts"
CONFIG = APP / "config"
SAMPLES = APP / "samples"
APP_VERSION = "1.0.0"
REGIONS = ["FRI", "Clock Tower", "ISBT", "Rajpur", "Clement Town", "Rispana"]
MODELS_ORDER = ["historical_climatology", "persistence", "linear_regression", "ridge_regression", "random_forest", "xgboost"]
HORIZONS = [24, 48, 72]


def ensure_dirs() -> None:
    for p in [APP, REPORTS, GEOMETRY / "regions", FORECASTING, VEGETATION, HISTORICAL, MODELS, OVERVIEW, CHARTS, CONFIG, SAMPLES]:
        p.mkdir(parents=True, exist_ok=True)


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)


def atomic_json(path: Path, value) -> None:
    payload = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False, default=_json_default).encode("utf-8") + b"\n"
    atomic_bytes(path, payload)


def _json_default(value):
    if isinstance(value, (pd.Timestamp,)): return value.isoformat()
    if hasattr(value, "item"): return value.item()
    raise TypeError(f"Not JSON serializable: {type(value).__name__}")


def clean_json_value(value):
    """Convert pandas/numpy values recursively and replace NaN/Inf with null."""
    if isinstance(value, dict): return {str(k): clean_json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [clean_json_value(v) for v in value]
    if isinstance(value, (pd.Timestamp,)): return value.isoformat()
    if pd.isna(value) if not isinstance(value, (dict, list, tuple)) else False: return None
    if isinstance(value, float) and not math.isfinite(value): return None
    if hasattr(value, "item"): return clean_json_value(value.item())
    return value


def slugify(name: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "_", str(name).strip().lower()).strip("_")


def write_markdown(path: Path, text: str) -> None:
    atomic_bytes(path, text.rstrip().encode("utf-8") + b"\n")
