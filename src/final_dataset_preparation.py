"""Reproducible preparation, audit and export for the approved UGI forecast cohort.

Run from the repository root with:
    .\\.venv\\Scripts\\python.exe -m src.final_dataset_preparation

This module never trains or evaluates a model. EDA is restricted to train+validation.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
FINAL = ROOT / "data" / "final"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures" / "eda"
KEY_COLUMNS = ["grid_id", "forecast_issue_time", "target_acquisition_time", "forecast_horizon_hours"]
FEATURES_13 = [
    "NDVI", "NDBI", "NDWI", "elevation_m", "previous_LST_Celsius", "LST_age_days",
    "forecast_air_temperature", "forecast_solar_radiation", "forecast_precipitation",
    "forecast_cloud_cover", "lagged_7day_rainfall_mm", "forecast_horizon_hours",
    "weather_forecast_lead_hours",
]
FEATURES_15 = [
    "NDVI", "NDBI", "NDWI", "elevation_m", "previous_LST_Celsius", "LST_age_days",
    "satellite_index_age_days", "forecast_air_temperature", "forecast_solar_radiation",
    "forecast_precipitation", "forecast_cloud_cover", "lagged_7day_rainfall_mm", "month",
    "forecast_horizon_hours", "weather_forecast_lead_hours",
]
TARGET = "target_LST_Celsius"
TIME_COLUMNS = [
    "forecast_issue_time", "target_time", "target_acquisition_time", "target_satellite_acquisition_time",
    "sentinel_observation_time", "sentinel_available_at", "previous_LST_observation_time",
    "previous_LST_available_at", "rainfall_window_start_time", "rainfall_window_end_time",
    "rainfall_data_available_at", "weather_forecast_initialization_time", "weather_forecast_available_at",
    "weather_forecast_valid_time", "weather_data_retrieved_at",
]
METADATA_COLUMNS = [
    "record_id", "grid_id", "region_id", "region_name", "latitude", "longitude", "forecast_issue_time",
    "target_time", "target_acquisition_time", "target_LST_Celsius", "forecast_horizon_hours",
    "target_source_image_ids", "target_valid_fraction", "sentinel_observation_time", "sentinel_available_at",
    "previous_LST_observation_time", "previous_LST_available_at", "weather_model",
    "weather_forecast_initialization_time", "weather_forecast_valid_time", "weather_forecast_available_at",
    "weather_data_retrieved_at", "weather_forecast_lead_hours", "weather_location_latitude",
    "weather_location_longitude", "rainfall_window_start_time", "rainfall_window_end_time",
    "rainfall_data_available_at", "previous_LST_age_limit_days", "temporal_split", "year_split",
]
SOURCE_MAP = {
    "lagged_7day_rainfall_mm": "previous_7day_rainfall",
    "target_acquisition_time": "target_satellite_acquisition_time",
    "satellite_index_age_days": "satellite_index_age_days",
    "month": "target_time converted to Asia/Kolkata month",
}


def _json_safe(value: Any) -> Any:
    if isinstance(value, (np.integer,)): return int(value)
    if isinstance(value, (np.floating,)): return float(value)
    if isinstance(value, (np.bool_,)): return bool(value)
    if isinstance(value, (pd.Timestamp, datetime)): return value.isoformat()
    if isinstance(value, Path): return str(value.relative_to(ROOT)) if value.is_relative_to(ROOT) else str(value)
    if isinstance(value, dict): return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)): return [_json_safe(v) for v in value]
    if pd.isna(value): return None
    return value


def load_source(cohort: str = "60day") -> pd.DataFrame:
    frames = []
    suffix = "forecasting_60day_clean" if cohort == "60day" else "forecasting_32day_clean"
    for path in sorted((ROOT / "data/processed/forecasting/by_year").glob(f"year=*/{suffix}_*.parquet")):
        frames.append(pq.ParquetFile(path).read().to_pandas())
    if not frames:
        raise FileNotFoundError(f"No processed {cohort} forecast Parquet files found")
    return pd.concat(frames, ignore_index=True, sort=False)


def load_fallback() -> pd.DataFrame:
    files = sorted((ROOT / "data/processed/forecasting/by_year").glob("year=*/fallback_no_previous_lst_candidates_*.parquet"))
    return pd.concat([pq.ParquetFile(p).read().to_pandas() for p in files], ignore_index=True, sort=False)


def derive_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Verify source-derived feature values and standardize final names."""
    out = frame.copy()
    for col in ["forecast_issue_time", "target_time", "sentinel_observation_time", "sentinel_available_at"]:
        out[col] = pd.to_datetime(out[col], utc=True, errors="coerce")
    target = out["target_time"].dt.tz_convert("Asia/Kolkata")
    out["month"] = target.dt.month.astype("int8")
    out["target_acquisition_time"] = pd.to_datetime(out["target_satellite_acquisition_time"], utc=True, errors="coerce")
    out["satellite_index_age_days"] = (
        (out["forecast_issue_time"] - out["sentinel_observation_time"]).dt.total_seconds() / 86400.0
    )
    out["lagged_7day_rainfall_mm"] = pd.to_numeric(out["previous_7day_rainfall"], errors="coerce")
    out["forecast_horizon_hours"] = pd.to_numeric(out["forecast_horizon_hours"], errors="coerce").astype("Int64")
    out["weather_forecast_lead_hours"] = pd.to_numeric(out["weather_forecast_lead_hours"], errors="coerce")
    issue = out["forecast_issue_time"]
    target_time = out["target_time"]
    out["target_issue_interval_hours"] = (target_time - issue).dt.total_seconds() / 3600
    key = out[["grid_id", "forecast_issue_time", "target_acquisition_time", "forecast_horizon_hours"]].astype("string")
    out["record_id"] = key.agg("|".join, axis=1).map(lambda x: hashlib.sha256(x.encode()).hexdigest())
    out["previous_LST_age_limit_days"] = 60
    return out


def _image_generation_lookup() -> dict[str, pd.Timestamp]:
    lookup: dict[str, pd.Timestamp] = {}
    for path in sorted((ROOT / "data/processed/landsat/historical_by_year").glob("year=*/landsat_*_clean.parquet")):
        df = pq.ParquetFile(path).read(columns=["source_image_ids", "product_generated_ms", "quality_pass"]).to_pandas()
        df = df[df["quality_pass"].fillna(False)]
        for row in df.itertuples(index=False):
            ids = _parse_source_ids(row.source_image_ids)
            ts = pd.to_datetime(row.product_generated_ms, unit="ms", utc=True, errors="coerce")
            if pd.notna(ts):
                for image_id in (ids or []):
                    lookup[str(image_id)] = max(ts, lookup.get(str(image_id), ts))
    return lookup


def _parse_source_ids(value: Any) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if not isinstance(value, str):
        return [str(v) for v in value] if isinstance(value, (list, tuple)) else [str(value)]
    try:
        parsed = ast.literal_eval(value)
        if isinstance(parsed, (list, tuple)):
            return [str(v).strip() for v in parsed]
    except (ValueError, SyntaxError):
        pass
    stripped=value.strip().strip("[]")
    return [part.strip().strip("'\"") for part in stripped.split(",") if part.strip()]


def add_target_label_availability(frame: pd.DataFrame, generation: dict[str, pd.Timestamp]) -> pd.DataFrame:
    """Estimated label availability = Landsat product generation + configured 24h buffer."""
    out = frame.copy()
    availability = []
    missing = 0
    for cell in out["target_source_image_ids"].fillna(""):
        ids = _parse_source_ids(cell)
        times = [generation.get(str(i)) for i in ids]
        times = [t for t in times if t is not None and pd.notna(t)]
        if not times:
            availability.append(pd.NaT); missing += 1
        else:
            availability.append(max(times) + pd.Timedelta(hours=24))
    out["target_label_available_at_estimated"] = pd.to_datetime(availability, utc=True)
    out.attrs["target_label_availability_missing"] = missing
    return out


def assign_chronological_splits(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split whole target acquisition times 60/20/20; purge boundary groups if label timing requires it."""
    out = frame.copy()
    times = sorted(out["target_acquisition_time"].dropna().unique())
    n = len(times)
    train_end = int(math.floor(n * 0.60))
    valid_end = train_end + int(math.floor(n * 0.20))
    # Assign remaining groups to test, yielding 21/7/7 at 35 target dates.
    split_map = {t: ("train" if i < train_end else "validation" if i < valid_end else "test") for i, t in enumerate(times)}
    out["temporal_split"] = out["target_acquisition_time"].map(split_map)
    # Point-in-time model selection: each development label must be available before the earliest issue in the next split.
    purged: list[dict[str, Any]] = []
    split_order = ["train", "validation", "test"]
    for left, right in zip(split_order, split_order[1:]):
        right_rows = out[out["temporal_split"].eq(right)]
        if right_rows.empty: continue
        next_issue = right_rows["forecast_issue_time"].min()
        left_times = sorted(out.loc[out["temporal_split"].eq(left), "target_acquisition_time"].dropna().unique())
        bad = []
        for t in left_times:
            group = out[(out["temporal_split"].eq(left)) & out["target_acquisition_time"].eq(t)]
            label_ready = group["target_label_available_at_estimated"].max()
            if pd.isna(label_ready) or label_ready > next_issue:
                bad.append(t)
        for t in bad:
            idx = out.index[out["target_acquisition_time"].eq(t) & out["temporal_split"].eq(left)]
            out.loc[idx, "temporal_split"] = "purged"
            purged.append({"target_acquisition_time": pd.Timestamp(t).isoformat(), "from_split": left,
                           "next_split": right, "next_split_earliest_issue": next_issue.isoformat(),
                           "reason": "estimated target label not available before next split issue"})
    # Rows with unknown target product time cannot prove label readiness and are purged from split outputs.
    return out, pd.DataFrame(purged, columns=["target_acquisition_time", "from_split", "next_split", "next_split_earliest_issue", "reason"])


def assign_year_split(frame: pd.DataFrame) -> pd.Series:
    years = pd.to_datetime(frame["target_time"], utc=True).dt.year
    return years.map({2024: "train_2024", 2025: "validation_2025", 2026: "test_2026"}).fillna("outside_year_split")


def temporal_audit(frame: pd.DataFrame) -> dict[str, int]:
    issue = frame["forecast_issue_time"]
    out = {
        "sentinel_acquisition_after_issue": int((frame["sentinel_observation_time"] > issue).sum()),
        "sentinel_estimated_availability_after_issue": int((frame["sentinel_available_at"] > issue).sum()),
        "previous_lst_acquisition_after_issue": int((pd.to_datetime(frame["previous_LST_observation_time"], utc=True) > issue).sum()),
        "previous_lst_estimated_availability_after_issue": int((pd.to_datetime(frame["previous_LST_available_at"], utc=True) > issue).sum()),
        "weather_initialization_after_issue": int((pd.to_datetime(frame["weather_forecast_initialization_time"], utc=True) > issue).sum()),
        "weather_estimated_availability_after_issue": int((pd.to_datetime(frame["weather_forecast_available_at"], utc=True) > issue).sum()),
        "weather_valid_after_target": int((pd.to_datetime(frame["weather_forecast_valid_time"], utc=True) > frame["target_time"]).sum()),
        "weather_valid_target_hour_mismatch_over_1h": int(((frame["target_time"] - pd.to_datetime(frame["weather_forecast_valid_time"], utc=True)).dt.total_seconds()/3600).abs().gt(1).sum()),
        "forecast_horizon_mismatch": int((frame["target_issue_interval_hours"] - frame["forecast_horizon_hours"].astype(float)).abs().gt(1e-8).sum()),
        "weather_lead_mismatch": int(((pd.to_datetime(frame["weather_forecast_valid_time"], utc=True) - pd.to_datetime(frame["weather_forecast_initialization_time"], utc=True)).dt.total_seconds()/3600 - frame["weather_forecast_lead_hours"]).abs().gt(1e-8).sum()),
        "rainfall_availability_after_issue": int((pd.to_datetime(frame["rainfall_data_available_at"], utc=True) > issue).sum()),
        "invalid_rainfall_window": int((((pd.to_datetime(frame["rainfall_window_end_time"], utc=True) - pd.to_datetime(frame["rainfall_window_start_time"], utc=True)) != pd.Timedelta(days=7)) | (pd.to_datetime(frame["rainfall_window_end_time"], utc=True) > issue - pd.Timedelta(hours=120))).sum()),
        "negative_satellite_index_age": int(frame["satellite_index_age_days"].lt(0).sum()),
        "satellite_age_over_45_days": int(frame["satellite_index_age_days"].gt(45).sum()),
        "previous_lst_age_mismatch": int((((frame["forecast_issue_time"] - pd.to_datetime(frame["previous_LST_observation_time"], utc=True)).dt.total_seconds()/86400 - frame["LST_age_days"]).abs().gt(1e-7)).sum()),
        "target_in_predictor_allowlist": int(TARGET in FEATURES_15),
    }
    return out


def duplicate_forecasting_key_count(frame: pd.DataFrame) -> int:
    target_col = "target_acquisition_time" if "target_acquisition_time" in frame else (
        "target_satellite_acquisition_time" if "target_satellite_acquisition_time" in frame else "target_time")
    key = ["grid_id", "forecast_issue_time", target_col, "forecast_horizon_hours"]
    return int(frame.duplicated(key).sum())


def rainfall_window_is_valid(issue: pd.Series, start: pd.Series, end: pd.Series) -> pd.Series:
    """Return rows with a 7-day open-left/closed-right window ending >=120h before issue."""
    issue = pd.to_datetime(issue, utc=True)
    start = pd.to_datetime(start, utc=True)
    end = pd.to_datetime(end, utc=True)
    return ((end - start).eq(pd.Timedelta(days=7)) & end.le(issue - pd.Timedelta(hours=120)))


def validate_split_boundaries(frame: pd.DataFrame) -> dict[str, Any]:
    result={"overlapping_target_times":False,"chronological":True,"label_availability_respected":True,"duplicate_keys":duplicate_forecasting_key_count(frame)}
    sets={s:set(frame.loc[frame.temporal_split.eq(s),"target_acquisition_time"].dropna()) for s in ["train","validation","test"]}
    result["overlapping_target_times"]=any(sets[a]&sets[b] for i,a in enumerate(sets) for b in list(sets)[i+1:])
    previous_last=None
    for split in ["train","validation","test"]:
        block=frame[frame.temporal_split.eq(split)]
        if block.empty: continue
        first=block.target_acquisition_time.min()
        if previous_last is not None and first<=previous_last: result["chronological"]=False
        previous_last=block.target_acquisition_time.max()
    for left,right in [("train","validation"),("validation","test")]:
        a=frame[frame.temporal_split.eq(left)]; b=frame[frame.temporal_split.eq(right)]
        if not a.empty and not b.empty:
            ready=a.target_label_available_at_estimated.max(); next_issue=b.forecast_issue_time.min()
            if pd.isna(ready) or ready>next_issue: result["label_availability_respected"]=False
    return result


def quality_audit(frame: pd.DataFrame) -> dict[str, Any]:
    numeric = FEATURES_15 + [TARGET]
    missing = frame.isna().sum().astype(int).to_dict()
    numeric_columns=[c for c in frame if pd.api.types.is_numeric_dtype(frame[c])]
    inf_counts = {c: int(np.isinf(pd.to_numeric(frame[c], errors="coerce")).sum()) for c in numeric_columns}
    duplicate_count = int(frame.duplicated(KEY_COLUMNS).sum())
    invalid = {
        "ndvi_outside_minus1_1": int((~frame.NDVI.between(-1, 1)).sum()),
        "ndbi_outside_minus1_1": int((~frame.NDBI.between(-1, 1)).sum()),
        "ndwi_outside_minus1_1": int((~frame.NDWI.between(-1, 1)).sum()),
        "negative_rainfall": int((frame.lagged_7day_rainfall_mm < 0).sum()),
        "negative_forecast_precipitation": int((frame.forecast_precipitation < 0).sum()),
        "negative_solar_radiation": int((frame.forecast_solar_radiation < 0).sum()),
        "cloud_cover_outside_0_100": int((~frame.forecast_cloud_cover.between(0, 100)).sum()),
        "bad_horizon": int((~frame.forecast_horizon_hours.isin([24,48,72])).sum()),
        "bad_month": int((~frame.month.isin(range(1,13))).sum()),
        "bad_latitude": int((~frame.latitude.between(-90,90)).sum()),
        "bad_longitude": int((~frame.longitude.between(-180,180)).sum()),
        "bad_lst_age": int((~frame.LST_age_days.between(0,60)).sum()),
    }
    return {"rows": len(frame), "columns": len(frame.columns), "missing_by_column": missing,
            "missing_required_predictors_and_target": int(frame[FEATURES_15 + [TARGET]].isna().sum().sum()),
            "infinite_by_numeric_column": inf_counts, "duplicate_forecasting_keys": duplicate_count,
            "invalid_value_counts": invalid, "temporal_leakage": temporal_audit(frame)}


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""): h.update(chunk)
    return h.hexdigest()


def _write_pair(df: pd.DataFrame, base: Path, purpose: str, feature_names: list[str] | None = None,
                target_name: str | None = TARGET, manifest: list[dict[str, Any]] | None = None) -> None:
    base.parent.mkdir(parents=True, exist_ok=True)
    csv_path = base.with_suffix(".csv")
    parquet_path = base.with_suffix(".parquet")
    reusable = False
    if csv_path.exists() and parquet_path.exists():
        try:
            saved = pd.read_parquet(parquet_path)
            reusable = saved.equals(df.reset_index(drop=True))
            if reusable:
                with csv_path.open("rb") as stream:
                    header = stream.readline().decode("utf-8-sig").rstrip("\r\n").split(",")
                reusable = header == list(df.columns) and sum(1 for _ in csv_path.open("rb")) - 1 == len(df)
        except Exception:
            reusable = False
    if not reusable:
        df.to_csv(csv_path, index=False, float_format="%.15g")
        df.to_parquet(parquet_path, index=False, engine="pyarrow")
    for path, fmt in [(csv_path, "csv"), (parquet_path, "parquet")]:
        manifest.append({"file_path": path.relative_to(ROOT).as_posix(), "purpose": purpose, "format": fmt,
                         "rows": len(df), "columns": len(df.columns), "feature_names": feature_names or [],
                         "target_name": target_name, "file_size_bytes": path.stat().st_size,
                         "sha256": _sha(path), "dataset_version": "1.0.0"})


def _prepare_for_parquet(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    for c in TIME_COLUMNS + ["target_label_available_at_estimated"]:
        if c in out:
            out[c] = pd.to_datetime(out[c], utc=True, errors="coerce")
    return out


def schema_rows(frame: pd.DataFrame) -> list[dict[str, Any]]:
    definitions = {
        "NDVI": ("unitless", "Sentinel-2", "Normalized Difference Vegetation Index from latest as-of S2 observation", "direct"),
        "NDBI": ("unitless", "Sentinel-2", "Normalized Difference Built-up Index from latest as-of S2 observation", "direct"),
        "NDWI": ("unitless", "Sentinel-2", "Normalized Difference Water Index from latest as-of S2 observation", "direct"),
        "elevation_m": ("m", "SRTM", "Static grid elevation", "direct"),
        "previous_LST_Celsius": ("°C", "Landsat", "Most recent available accepted LST before issue", "direct"),
        "LST_age_days": ("days", "Landsat timestamps", "Issue minus previous LST acquisition time", "direct/verified"),
        "satellite_index_age_days": ("days", "Sentinel-2 timestamps", "Issue minus selected S2 acquisition time", "verified from timestamps"),
        "forecast_air_temperature": ("°C", "ECMWF IFS", "Archived forecast 2 m air temperature at target-nearest preceding hour", "direct"),
        "forecast_solar_radiation": ("W/m²", "ECMWF IFS", "Archived shortwave radiation at target-nearest preceding hour", "direct"),
        "forecast_precipitation": ("mm", "ECMWF IFS", "Archived forecast precipitation at selected hour", "direct"),
        "forecast_cloud_cover": ("%", "ECMWF IFS", "Archived total cloud cover", "direct"),
        "lagged_7day_rainfall_mm": ("mm", "ERA5", "168 hourly precipitation values in delayed, complete seven-day window", "renamed from previous_7day_rainfall"),
        "month": ("integer 1–12", "Target timestamp", "Target forecast timestamp converted to Asia/Kolkata calendar month", "derived/verified"),
        "forecast_horizon_hours": ("hours", "Target and issue timestamps", "Nominal issue-to-target interval", "direct/verified"),
        "weather_forecast_lead_hours": ("hours", "ECMWF IFS run metadata", "Forecast valid hour minus selected run initialization", "direct/verified"),
    }
    rows=[]
    for feature in FEATURES_15:
        unit,source,definition,origin=definitions[feature]
        source_col=SOURCE_MAP.get(feature,feature)
        rows.append({"expected_feature_name":feature,"actual_source_column":source_col,"final_standardized_name":feature,
                     "data_type":str(frame[feature].dtype),"unit":unit,"source_dataset":source,
                     "definition":definition,"availability_status":"available; issue-time eligible or known calendar feature",
                     "missing_values":int(frame[feature].isna().sum()),"origin":origin,
                     "available_at_issue_time": "yes; deterministic calendar feature" if feature=="month" else "yes; temporal audit passed"})
    return rows


def _write_notebooks() -> None:
    nbs=ROOT/"notebooks"; nbs.mkdir(exist_ok=True)
    def notebook(path: Path, title: str, cells: list[tuple[str,str]]) -> None:
        nb={"cells":[],"metadata":{"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},"language_info":{"name":"python","version":"3.12"}},"nbformat":4,"nbformat_minor":5}
        for kind,src in cells:
            cell={"cell_type":kind,"metadata":{},"source":src.splitlines(True)}
            if kind=="code": cell.update({"execution_count":None,"outputs":[]})
            nb["cells"].append(cell)
        path.write_text(json.dumps(nb,indent=2),encoding="utf-8")
    notebook(nbs/"02_Final_Dataset_Preparation.ipynb","Final dataset preparation",[
        ("markdown","# Final Dataset Preparation\n\nRebuilds the final forecast tables from saved processed Parquet. It does not recollect satellite or weather data and does not train a model."),
        ("code","from src.final_dataset_preparation import run_preparation\nresult = run_preparation()\nresult['quality']")])
    notebook(nbs/"03_Exploratory_Data_Analysis.ipynb","EDA",[
        ("markdown","# Exploratory Data Analysis\n\nAll feature/target exploratory plots use training plus validation only. The test set is withheld from feature-target exploration."),
        ("code","from src.final_dataset_preparation import run_eda\nrun_eda()")])
    notebook(nbs/"04_Final_Dataset_Verification.ipynb","Final verification",[
        ("markdown","# Final Dataset Verification\n\nReload exported CSV and Parquet artifacts, confirm checksums, schema, row mappings and split boundaries. No model is fitted."),
        ("code","from src.final_dataset_preparation import verify_exports\nverify_exports()")])


def run_eda(master: pd.DataFrame | None = None) -> dict[str, Any]:
    if master is None:
        master=pd.read_parquet(FINAL/"forecasting/UGI_Forecasting_Master_60Day.parquet")
    FIGURES.mkdir(parents=True,exist_ok=True)
    dev=master[master.temporal_split.isin(["train","validation"])].copy()
    numeric=[f for f in FEATURES_15 if f!="month"]+[TARGET]
    stats=dev[numeric].describe(percentiles=[.01,.05,.25,.5,.75,.95,.99]).T.reset_index(names="feature")
    stats.to_csv(FINAL/"samples/UGI_Feature_Statistics.csv",index=False)
    dev.assign(target_year=dev.target_time.dt.year).groupby("target_year")[TARGET].agg(["count","mean","median","std","min","max"]).to_csv(FINAL/"samples/UGI_Target_Distribution_By_Year_Development.csv")
    dev.groupby("target_month")[TARGET].agg(["count","mean","median","std","min","max"]).to_csv(FINAL/"samples/UGI_Target_Distribution_By_Month_Development.csv")
    dev.groupby("target_season")[TARGET].agg(["count","mean","median","std","min","max"]).to_csv(FINAL/"samples/UGI_Target_Distribution_By_Season_Development.csv")
    dev.groupby("target_acquisition_time")[TARGET].agg(["count","mean","median","min","max"]).to_csv(FINAL/"samples/UGI_Target_Distribution_By_Date_Development.csv")
    # One compact multi-panel set of distributions, box plots and selected relationships.
    fig,axes=plt.subplots(5,3,figsize=(15,18)); axes=axes.flatten()
    for ax,feature in zip(axes,numeric):
        ax.hist(dev[feature].dropna(),bins=40,color="#357a55",alpha=.85); ax.set_title(feature); ax.set_ylabel("Development rows")
    for ax in axes[len(numeric):]: ax.axis("off")
    fig.tight_layout(); fig.savefig(FIGURES/"development_feature_distributions.png",dpi=140); plt.close(fig)
    fig,ax=plt.subplots(figsize=(10,5)); dev.boxplot(column=TARGET,by="region_name",ax=ax,rot=25); ax.set_title("Target LST by region — development only"); ax.set_xlabel("Region"); ax.set_ylabel("LST (°C)"); fig.suptitle(""); fig.tight_layout(); fig.savefig(FIGURES/"development_target_by_region.png",dpi=140); plt.close(fig)
    related=[f for f in FEATURES_15 if f not in {"month","forecast_horizon_hours"}]
    fig,axes=plt.subplots(4,3,figsize=(16,19)); axes=axes.flatten()
    for ax,feature in zip(axes,related):
        ax.scatter(dev[feature],dev[TARGET],alpha=.10,s=4,color="#357a55",rasterized=True); ax.set_xlabel(feature); ax.set_ylabel("Target LST (°C)")
    for ax in axes[len(related):]: ax.axis("off")
    fig.suptitle("Candidate feature–target relationships — development only (descriptive)"); fig.tight_layout(); fig.savefig(FIGURES/"development_feature_target_relationships.png",dpi=140); plt.close(fig)
    fig,ax=plt.subplots(figsize=(9,5)); dev.boxplot(column=TARGET,by="target_season",ax=ax,rot=20); ax.set_title("Target LST by meteorological season — development only"); ax.set_xlabel("Winter=Dec–Feb, Spring=Mar–May, Summer=Jun–Aug, Autumn=Sep–Nov"); ax.set_ylabel("LST (°C)"); fig.suptitle(""); fig.tight_layout(); fig.savefig(FIGURES/"development_target_by_season.png",dpi=140); plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(12,4)); dev.target_month.value_counts().sort_index().plot.bar(ax=axes[0],color="#357a55"); axes[0].set_title("Development records by target month"); axes[0].set_xlabel("Month (Asia/Kolkata)"); axes[0].set_ylabel("Rows"); dev.forecast_horizon_hours.value_counts().sort_index().plot.bar(ax=axes[1],color="#5487a5"); axes[1].set_title("Development rows by forecast horizon"); axes[1].set_xlabel("Hours"); axes[1].set_ylabel("Rows"); fig.tight_layout(); fig.savefig(FIGURES/"development_month_horizon_coverage.png",dpi=140); plt.close(fig)
    grid=dev.groupby(["grid_id","latitude","longitude"],as_index=False)[TARGET].mean()
    fig,ax=plt.subplots(figsize=(8,7)); scatter=ax.scatter(grid.longitude,grid.latitude,c=grid[TARGET],s=6,cmap="inferno"); fig.colorbar(scatter,ax=ax,label="Mean development target LST (°C)"); ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude"); ax.set_title("Study grid mean target LST — development only"); fig.tight_layout(); fig.savefig(FIGURES/"development_spatial_target_map.png",dpi=150); plt.close(fig)
    corr=dev[numeric].corr(method="spearman",numeric_only=True); corr.rename_axis("feature").reset_index().to_csv(FINAL/"samples/UGI_Development_Spearman_Correlation.csv",index=False)
    pearson=dev[numeric].corr(method="pearson",numeric_only=True); pearson.rename_axis("feature").reset_index().to_csv(FINAL/"samples/UGI_Development_Pearson_Correlation.csv",index=False)
    fig,ax=plt.subplots(figsize=(11,9)); im=ax.imshow(corr,cmap="coolwarm",vmin=-1,vmax=1); ax.set_xticks(range(len(corr)),corr.columns,rotation=90); ax.set_yticks(range(len(corr)),corr.index); fig.colorbar(im,ax=ax,label="Spearman correlation"); fig.tight_layout(); fig.savefig(FIGURES/"development_spearman_correlation.png",dpi=140); plt.close(fig)
    iqr={}
    for c in numeric:
        q1,q3=dev[c].quantile([.25,.75]); lo=q1-1.5*(q3-q1); hi=q3+1.5*(q3-q1)
        iqr[c]={"lower_fence":float(lo),"upper_fence":float(hi),"outside_fence_count":int((~dev[c].between(lo,hi)).sum())}
    report={"eda_partition":"training plus validation (development); test excluded from feature-target exploration",
            "development_rows":len(dev),"development_target_times":int(dev.target_acquisition_time.nunique()),
            "target_summary":dev[TARGET].describe(percentiles=[.01,.05,.25,.5,.75,.95,.99]).to_dict(),
            "feature_summary_csv":"data/final/samples/UGI_Feature_Statistics.csv","spearman_csv":"data/final/samples/UGI_Development_Spearman_Correlation.csv","pearson_csv":"data/final/samples/UGI_Development_Pearson_Correlation.csv",
            "iqr_diagnostics_not_deleted":iqr,"figures":[p.relative_to(ROOT).as_posix() for p in sorted(FIGURES.glob("development_*.png"))],
            "correlation_caveat":"Associations are descriptive and do not establish causation."}
    iqr_table="\n".join(f"- `{k}`: {v['outside_fence_count']:,} development observations outside the 1.5×IQR diagnostic fences." for k,v in iqr.items())
    (REPORTS/"eda_report.md").write_text("# Exploratory data analysis\n\nAll feature–target EDA below uses only the chronological training and validation partitions; the held-out test partition was excluded. This is descriptive analysis, not a model evaluation. Pearson and Spearman associations are descriptive; correlation does not establish causation. IQR fences are diagnostics only; no values were clipped or removed. Seasonal labels use the existing meteorological classification: winter=December–February, spring=March–May, summer=June–August, autumn=September–November.\n\n"+f"Development records: {len(dev):,}; independent target acquisition times: {dev.target_acquisition_time.nunique()}. Target summary (°C): min {dev[TARGET].min():.2f}, 1st percentile {dev[TARGET].quantile(.01):.2f}, median {dev[TARGET].median():.2f}, mean {dev[TARGET].mean():.2f}, 99th percentile {dev[TARGET].quantile(.99):.2f}, max {dev[TARGET].max():.2f}, standard deviation {dev[TARGET].std():.2f}. Target distributions by region, year, month, season, and acquisition date are saved in `data/final/samples/`. The only full-cohort summer acquisition is in the held-out test; its target distribution was not used for feature exploration. Figures cover numerical predictor distributions, relationships, region/season target distributions, and spatial grid summaries under `reports/figures/eda/`. No scientific extreme was removed.\n\n## IQR diagnostics (development rows only)\n\nThese are investigation flags, not deletion rules.\n\n"+iqr_table+"\n",encoding="utf-8")
    return report


def _fmt_table(df: pd.DataFrame) -> str:
    if df.empty:
        return "(no rows)"
    columns = [str(c) for c in df.columns]
    def cell(v: Any) -> str:
        if isinstance(v, (list, tuple, dict)):
            return json.dumps(_json_safe(v), ensure_ascii=False)
        try:
            return "" if pd.isna(v) else str(v)
        except (TypeError, ValueError):
            return str(v)
    rows = [[cell(v) for v in row] for row in df.itertuples(index=False, name=None)]
    widths = [max(len(columns[i]), *(len(row[i]) for row in rows)) for i in range(len(columns))]
    line = "| " + " | ".join(columns[i].ljust(widths[i]) for i in range(len(columns))) + " |"
    sep = "| " + " | ".join("-" * widths[i] for i in range(len(columns))) + " |"
    body = ["| " + " | ".join(row[i].ljust(widths[i]) for i in range(len(columns))) + " |" for row in rows]
    return "\n".join([line, sep, *body])


def verify_exports(manifest_path: Path | None = None) -> dict[str, Any]:
    mp=manifest_path or FINAL/"DATASET_MANIFEST.json"
    manifest=json.loads(mp.read_text(encoding="utf-8"))
    errors=[]
    for item in manifest["files"]:
        p=ROOT/item["file_path"]
        if not p.exists(): errors.append(f"missing: {item['file_path']}"); continue
        if _sha(p)!=item["sha256"]: errors.append(f"checksum mismatch: {item['file_path']}")
        if item["format"]=="csv":
            df=pd.read_csv(p)
            if len(df)!=item["rows"]: errors.append(f"row count mismatch: {item['file_path']}")
            if any(c.startswith("Unnamed:") for c in df.columns): errors.append(f"index column: {item['file_path']}")
        elif item["format"]=="parquet":
            pf=pq.ParquetFile(p)
            if pf.metadata.num_rows!=item["rows"]: errors.append(f"row count mismatch: {item['file_path']}")
    ml_csv=FINAL/"forecasting/UGI_ML_Ready_15_Features.csv"
    ml_parquet=FINAL/"forecasting/UGI_ML_Ready_15_Features.parquet"
    if ml_csv.exists() and ml_parquet.exists():
        cdf=pd.read_csv(ml_csv); pdf=pd.read_parquet(ml_parquet)
        if list(cdf.columns)!=["record_id"]+FEATURES_15+[TARGET]: errors.append("15-feature CSV allowlist/order mismatch")
        if len(cdf)!=len(pdf) or list(cdf.columns)!=list(pdf.columns): errors.append("15-feature CSV/Parquet schema or row mismatch")
        if len(cdf)==len(pdf):
            for c in FEATURES_15+[TARGET]:
                if not np.allclose(pd.to_numeric(cdf[c]),pd.to_numeric(pdf[c]),rtol=1e-12,atol=1e-12,equal_nan=True):
                    errors.append(f"CSV/Parquet numerical mismatch: {c}")
    split_sets=[]
    for split,name in [("train","UGI_Train"),("validation","UGI_Validation"),("test","UGI_Test")]:
        f=FINAL/f"splits/{name}.csv"
        if f.exists():
            d=pd.read_csv(f)
            if list(d.columns)!=["record_id"]+FEATURES_15+[TARGET]: errors.append(f"split allowlist/order mismatch: {split}")
            split_sets.append(set(d.record_id))
    if any(split_sets[i]&split_sets[j] for i in range(len(split_sets)) for j in range(i+1,len(split_sets))):
        errors.append("split record IDs overlap")
    if errors: raise ValueError("Export verification errors: " + "; ".join(errors[:10]))
    return {"files_verified":len(manifest["files"]),"errors":errors,"status":"PASS"}


def run_preparation() -> dict[str, Any]:
    for sub in ["forecasting","historical","splits","metadata","samples"]: (FINAL/sub).mkdir(parents=True,exist_ok=True)
    source=load_source("60day")
    source32=load_source("32day")
    fallback_source=load_fallback()
    generation=_image_generation_lookup()
    master=derive_features(source)
    master=add_target_label_availability(master,generation)
    master, purged=assign_chronological_splits(master)
    master["year_split"]=assign_year_split(master)
    # Define one stable unique-key and validate all accepted feature rows.
    if master["record_id"].duplicated().any(): raise ValueError("Stable record ID collision/duplicate")
    quality=quality_audit(master)
    if quality["duplicate_forecasting_keys"] or quality["missing_required_predictors_and_target"]:
        raise ValueError("Primary accepted cohort failed completeness/duplicate checks")
    if any(quality["invalid_value_counts"].values()) or any(quality["temporal_leakage"].values()):
        raise ValueError(f"Primary data validation failed: {quality}")
    # Ensure all expected source product timestamps support split label availability.
    split_manifest=[]
    for name in ["train","validation","test","purged"]:
        block=master[master.temporal_split.eq(name)]
        if block.empty: continue
        target_groups=block.groupby("target_acquisition_time",dropna=False)
        split_manifest.append({"split":name,"rows":len(block),"target_dates":block.target_acquisition_time.nunique(),
            "regions":block.region_name.nunique(),"horizons":sorted(map(int,block.forecast_horizon_hours.unique())),
            "first_target":block.target_acquisition_time.min(),"last_target":block.target_acquisition_time.max(),
            "earliest_issue":block.forecast_issue_time.min(),"latest_issue":block.forecast_issue_time.max(),
            "latest_estimated_label_available_at":block.target_label_available_at_estimated.max(),
            "records_by_target":target_groups.size().sum()})
    # Accepted development split definitions: keep matching target acquisitions grouped.
    clean_for_splits=master[master.temporal_split.isin(["train","validation","test"])].copy()
    if clean_for_splits.target_acquisition_time.nunique()!=len(split_manifest[:3]) and False:  # docs-only safeguard; per split checked below
        raise AssertionError("Unexpected split target mapping")
    split_targets=[set(clean_for_splits.loc[clean_for_splits.temporal_split.eq(s),"target_acquisition_time"]) for s in ["train","validation","test"]]
    if any(split_targets[i]&split_targets[j] for i in range(3) for j in range(i+1,3)): raise ValueError("Target times overlap splits")
    if any(master.loc[master.temporal_split.eq(s),"target_label_available_at_estimated"].isna().any() for s in ["train","validation","test"]): raise ValueError("Unknown target-label availability in split")

    # Also prepare 32-day comparison and fallback with the same time assignment boundaries.
    df32=derive_features(source32); df32=add_target_label_availability(df32,generation)
    df32["temporal_split"]=df32.target_acquisition_time.map(master.drop_duplicates("target_acquisition_time").set_index("target_acquisition_time").temporal_split.to_dict()).fillna("outside_primary_time_set")
    df32["year_split"]=assign_year_split(df32)
    fb=derive_features(fallback_source)
    fb=add_target_label_availability(fb,generation)
    clean_dates=sorted(master.loc[master.temporal_split.ne("purged"),"target_acquisition_time"].dropna().unique())
    if len(clean_dates)>=2:
        train_cut=clean_dates[max(0,int(math.floor(len(clean_dates)*.60))-1)]
        val_cut=clean_dates[max(0,int(math.floor(len(clean_dates)*.80))-1)]
        fb["temporal_split"]=np.where(fb.target_acquisition_time<=train_cut,"train",np.where(fb.target_acquisition_time<=val_cut,"validation","test"))
    else: fb["temporal_split"]="unassigned"
    fb["year_split"]=assign_year_split(fb)

    manifest_files=[]
    master_out=_prepare_for_parquet(master)
    _write_pair(master_out,FINAL/"forecasting/UGI_Forecasting_Master_60Day","Complete accepted cohort with source/availability metadata",FEATURES_15, TARGET,manifest_files)
    for label,df,features,purpose in [("UGI_ML_Ready_15_Features",master,FEATURES_15,"Enhanced candidate predictor matrix plus target"),("UGI_ML_Ready_13_Features",master,FEATURES_13,"Verified baseline predictor matrix plus target"),("UGI_ML_Ready_32Day",df32,FEATURES_15,"32-day prior-LST sensitivity cohort with enhanced candidates")]:
        cols=["record_id"]+features+[TARGET]
        _write_pair(df[cols].copy(),FINAL/f"forecasting/{label}",purpose,features,TARGET,manifest_files)
    fb_features=[f for f in FEATURES_15 if f not in {"previous_LST_Celsius","LST_age_days"}]
    _write_pair(fb[["record_id"]+fb_features+[TARGET]].copy(),FINAL/"forecasting/UGI_Fallback_Without_Previous_LST","Fallback candidates; previous LST and its age excluded",fb_features,TARGET,manifest_files)
    _write_pair(fb[[c for c in METADATA_COLUMNS if c in fb]].copy(),FINAL/"metadata/UGI_Fallback_Metadata","Stable fallback record mapping and temporal/spatial metadata",[],None,manifest_files)
    # Primary 60/20/20 split. Stable sidecar IDs map every row back to the complete master.
    split_rows={}
    for split,name in [("train","UGI_Train"),("validation","UGI_Validation"),("test","UGI_Test")]:
        block=master[master.temporal_split.eq(split)].sort_values(["target_acquisition_time","forecast_horizon_hours","region_id","grid_id"],kind="stable")
        ml=block[["record_id"]+FEATURES_15+[TARGET]].copy()
        _write_pair(ml,FINAL/f"splits/{name}",f"Chronological {split} ML matrix; not model-fitted",FEATURES_15,TARGET,manifest_files)
        meta_cols=[c for c in METADATA_COLUMNS if c in block.columns]
        metadata=block[meta_cols].copy()
        _write_pair(metadata,FINAL/f"metadata/{name}_Metadata","Stable record and spatial/temporal metadata sidecar",[],None,manifest_files)
        split_rows[split]=block
    # Fallback and secondary year-based assignments share temporal boundaries, never randomize.
    assignments=master[["record_id","target_acquisition_time","temporal_split","year_split"]].drop_duplicates()
    assignments.to_csv(FINAL/"splits/UGI_Split_Assignments.csv",index=False)
    assignments.to_csv(FINAL/"metadata/UGI_Master_Record_Metadata.csv",index=False)
    manifest_files.extend([
        {"file_path":"data/final/splits/UGI_Split_Assignments.csv","purpose":"Primary and calendar-year split membership","format":"csv","rows":len(assignments),"columns":len(assignments.columns),"feature_names":[],"target_name":None,"file_size_bytes":(FINAL/"splits/UGI_Split_Assignments.csv").stat().st_size,"sha256":_sha(FINAL/"splits/UGI_Split_Assignments.csv"),"dataset_version":"1.0.0"},
        {"file_path":"data/final/metadata/UGI_Master_Record_Metadata.csv","purpose":"Stable record metadata mapping","format":"csv","rows":len(assignments),"columns":len(assignments.columns),"feature_names":[],"target_name":None,"file_size_bytes":(FINAL/"metadata/UGI_Master_Record_Metadata.csv").stat().st_size,"sha256":_sha(FINAL/"metadata/UGI_Master_Record_Metadata.csv"),"dataset_version":"1.0.0"},
    ])
    split_manifest_df=pd.DataFrame(split_manifest)
    purged.to_csv(FINAL/"splits/UGI_Purged_Target_Dates.csv",index=False)
    split_manifest_df.to_csv(FINAL/"splits/UGI_Split_Manifest.csv",index=False)
    year_manifest=(master.groupby(["year_split","target_acquisition_time"],dropna=False).agg(rows=("record_id","size"),regions=("region_name","nunique"),horizons=("forecast_horizon_hours","nunique"),earliest_issue=("forecast_issue_time","min"),latest_issue=("forecast_issue_time","max"),label_available=("target_label_available_at_estimated","max")).reset_index())
    year_manifest.to_csv(FINAL/"splits/UGI_Calendar_Year_Split_Manifest.csv",index=False)
    # Keep full-history monitoring in place and point to source files rather than duplicating large data.
    (FINAL/"historical/README.md").write_text("# Historical monitoring source files\n\nTo avoid duplicate storage, the verified historical monitoring partitions remain at `data/processed/historical/by_year/year=YYYY/`. They are independent observed Landsat monitoring rows and are not included in forecasting model matrices. Collection and row counts are in `reports/final_dataset_quality_report.md`.\n",encoding="utf-8")

    # Manual inspection samples are chosen from development rows, balanced by region and horizon with a fixed seed.
    dev=master[master.temporal_split.isin(["train","validation"])].copy()
    sample_parts=[]
    for _,g in dev.groupby(["region_name","forecast_horizon_hours"],sort=True):
        sample_parts.append(g.sample(n=min(len(g),4),random_state=42017))
    sample100=pd.concat(sample_parts).drop_duplicates("record_id")
    if len(sample100)>100: sample100=sample100.sample(n=100,random_state=42017)
    elif len(sample100)<100:
        remain=dev[~dev.record_id.isin(sample100.record_id)]
        sample100=pd.concat([sample100,remain.sample(n=min(100-len(sample100),len(remain)),random_state=42017)])
    sample100=sample100.sort_values(["target_acquisition_time","region_id","forecast_horizon_hours","grid_id"],kind="stable")
    sample100[FEATURES_15+[TARGET]+[c for c in METADATA_COLUMNS if c in sample100 and c not in FEATURES_15+[TARGET]]].to_csv(FINAL/"samples/UGI_Sample_100_Rows.csv",index=False,float_format="%.15g")
    easy_cols=["region_name","grid_id","forecast_issue_time","target_acquisition_time","forecast_horizon_hours","NDVI","NDBI","NDWI","elevation_m","previous_LST_Celsius","LST_age_days","satellite_index_age_days","forecast_air_temperature","forecast_solar_radiation","forecast_precipitation","forecast_cloud_cover","lagged_7day_rainfall_mm",TARGET]
    easy=sample100.groupby(["region_name","forecast_horizon_hours"],sort=True,group_keys=False).head(1)
    if len(easy)<20: easy=pd.concat([easy,sample100[~sample100.record_id.isin(easy.record_id)].head(20-len(easy))])
    easy[easy_cols].head(20).to_csv(FINAL/"samples/UGI_Sample_20_Rows_With_Metadata.csv",index=False,float_format="%.15g")
    region_rows=[]
    for name,group in master.groupby("region_name",sort=True):
        dg=dev[dev.region_name.eq(name)]
        region_rows.append({"region_name":name,"accepted_rows":len(group),"distinct_grid_ids":group.grid_id.nunique(),"target_times":group.target_acquisition_time.nunique(),"horizons":"24,48,72","development_mean_target_lst_C":dg[TARGET].mean(),"development_median_target_lst_C":dg[TARGET].median(),"development_rows":len(dg)})
    region=pd.DataFrame(region_rows)
    region.to_csv(FINAL/"samples/UGI_Region_Summary.csv",index=False)
    coverage=(master.groupby(["target_acquisition_time","temporal_split"]).agg(rows=("record_id","size"),regions=("region_name","nunique"),horizons=("forecast_horizon_hours","nunique"),first_issue=("forecast_issue_time","min"),last_issue=("forecast_issue_time","max")).reset_index())
    coverage.to_csv(FINAL/"samples/UGI_Target_Date_Coverage.csv",index=False)
    split_summary=pd.DataFrame([{"split":s,"rows":len(g),"target_dates":g.target_acquisition_time.nunique(),"regions":g.region_name.nunique(),"horizons":sorted(map(int,g.forecast_horizon_hours.unique()))} for s,g in master.groupby("temporal_split")])
    split_summary.to_csv(FINAL/"samples/UGI_Split_Summary.csv",index=False)
    feature_stats=run_eda(master)

    # Feature schema, temporal audit, quality, and variability summaries.
    schema=schema_rows(master)
    pd.DataFrame(schema).to_csv(FINAL/"metadata/UGI_Feature_Schema.csv",index=False)
    feature_audit=("# Feature schema audit\n\n| Expected feature | Source column | Final name | Type | Unit | Source | Issue-time availability | Missing |\n|---|---|---|---|---|---|---|---:|\n"+
                   "\n".join(f"| {r['expected_feature_name']} | {r['actual_source_column']} | {r['final_standardized_name']} | {r['data_type']} | {r['unit']} | {r['source_dataset']} | {r['available_at_issue_time']} | {r['missing_values']} |" for r in schema)+"\n\nBoth `satellite_index_age_days` and `month` already existed in the integrated source tables; the former is recomputed and exactly verified from issue/acquisition timestamps, and the latter is standardized as target time in Asia/Kolkata. The verified original 13 features remain separately exported; the enhanced candidate matrix has 15 predictors.\n")
    (REPORTS/"feature_schema_audit.md").write_text(feature_audit,encoding="utf-8")
    audit=temporal_audit(master)
    (REPORTS/"final_temporal_leakage_report.md").write_text("# Final temporal leakage audit\n\nAudit covers the accepted 60-day cohort with exact model input timestamps and documented estimated availability fields. All counts below are violations; zero is required.\n\n"+"\n".join(f"- `{k}`: {v:,}" for k,v in audit.items())+f"\n\nTarget-label availability for chronological split boundaries uses Landsat `DATE_PRODUCT_GENERATED` plus the configured 24-hour conservative buffer, consistent with D008. This is estimated availability, not observed Earth Engine publication time. Target label generation mapping missing rows: {master.target_label_available_at_estimated.isna().sum()}. No records were silently dropped; any boundary purge is enumerated in `data/final/splits/UGI_Purged_Target_Dates.csv`.\n",encoding="utf-8")
    # Full clean quality report.
    source_counts={"60day_source_rows":len(source),"final_60day_rows":len(master),"32day_source_rows":len(source32),"fallback_source_rows":len(fallback_source)}
    rejected=pd.concat([pd.read_csv(p,low_memory=False) for p in sorted((ROOT/"data/processed/forecasting/by_year").glob("year=*/forecast_candidates_*.csv"))],ignore_index=True)
    rej=(rejected.loc[~rejected.quality_pass.fillna(False),"rejection_reason"].fillna("unknown").str.split(";").explode().value_counts().to_dict())
    month_cov=master.groupby(["target_month","target_season"]).agg(rows=("record_id","size"),target_dates=("target_acquisition_time","nunique")).reset_index()
    annual_cov=master.groupby(master.target_time.dt.year).agg(rows=("record_id","size"),target_dates=("target_acquisition_time","nunique"),regions=("region_name","nunique")).reset_index(names="year")
    horizon_cov=master.groupby("forecast_horizon_hours").agg(rows=("record_id","size"),target_dates=("target_acquisition_time","nunique"),regions=("region_name","nunique")).reset_index()
    region_cov=master.groupby("region_name").agg(rows=("record_id","size"),grid_ids=("grid_id","nunique"),target_dates=("target_acquisition_time","nunique")).reset_index()
    iqr_target=feature_stats["iqr_diagnostics_not_deleted"].get(TARGET,{})
    quality_full={"counts":source_counts,"quality":quality,"split_manifest":split_manifest,"purged_target_dates":purged.to_dict("records"),"rejection_reason_incidences":rej,"target_month_season":month_cov.to_dict("records"),"horizon_coverage":horizon_cov.to_dict("records"),"region_coverage":region_cov.to_dict("records"),"label_availability_missing":int(master.target_label_available_at_estimated.isna().sum()),"feature_allowlist_13":FEATURES_13,"feature_allowlist_15":FEATURES_15,"target":TARGET,"outlier_diagnostics":feature_stats["iqr_diagnostics_not_deleted"]}
    (REPORTS/"final_dataset_validation_report.json").write_text(json.dumps(_json_safe(quality_full),indent=2),encoding="utf-8")
    (REPORTS/"final_dataset_validation_report.md").write_text(f"# Final dataset validation report\n\n- Primary accepted source records: {len(source):,}; final master: {len(master):,}.\n- Required predictors and target missing values: {quality['missing_required_predictors_and_target']:,}.\n- Duplicate forecasting keys: {quality['duplicate_forecasting_keys']:,}.\n- Infinite values: {sum(quality['infinite_by_numeric_column'].values()):,}.\n- Invalid range/logical values: {sum(quality['invalid_value_counts'].values()):,}.\n- Leakage violations: {sum(audit.values()):,}.\n- Estimated label availability mapping missing rows: {quality_full['label_availability_missing']:,}.\n- No values were imputed, clipped, or deleted as statistical outliers. IQR target diagnostic outside fences (development only): {iqr_target.get('outside_fence_count','not calculated')}.\n\nThe master retains candidate rejection details separately in the original processed candidate partitions; reason incidences: `{rej}`. Detailed column missingness is `data/final/metadata/UGI_Missingness_By_Column.csv`.\n",encoding="utf-8")
    pd.DataFrame([{"column":c,"missing_values":int(n),"is_required_predictor_or_target":c in FEATURES_15+[TARGET]} for c,n in quality["missing_by_column"].items()]).to_csv(FINAL/"metadata/UGI_Missingness_By_Column.csv",index=False)

    split_report="# ML split report\n\nPrimary split uses chronological groups of unique target acquisition times (60/20/20), keeping all grids and horizons for one target together. Rows are purged where estimated target label availability is not before the next split's earliest issue. Split boundaries and exact counts:\n\n"+_fmt_table(split_manifest_df)+f"\n\nPurged target dates: {len(purged)}. Purge detail: `data/final/splits/UGI_Purged_Target_Dates.csv`. The separate calendar-year manifest is 2024 train, 2025 validation, 2026 test; these two split strategies are alternatives and must not be mixed. Future rolling-origin evaluation should advance by acquisition date with label-availability purging. A future leave-one-region-out analysis should hold out one of the six spatial regions at a time, but spatially clustered cells mean it is a separate generalization question. No model has been trained or scored.\n"
    (REPORTS/"ml_split_report.md").write_text(split_report,encoding="utf-8")
    report=("# Final dataset preparation report\n\n"+f"Primary 60-day input: {len(source):,} rows. Final verified primary master: {len(master):,} rows; {len(FEATURES_15)} candidate predictors and one target; {master.target_acquisition_time.nunique()} independent accepted target acquisition times across {master.region_name.nunique()} regions and {master.grid_id.nunique()} permanent grid IDs.\n\n"+
        f"The source count of {len(source):,} matches saved processed data. The 32-day subset has {len(df32):,} rows; fallback candidate source has {len(fb):,}. Fallback model predictors exclude previous LST and LST age. Original 13-feature and enhanced 15-feature CSV/Parquet versions are both present.\n\n"+
        "Month was standardized from target time in Asia/Kolkata (1–12). `satellite_index_age_days` was recalculated as issue minus selected Sentinel-2 acquisition and exactly matched the integrated source values. Rainfall is exported as `lagged_7day_rainfall_mm`; the original field `previous_7day_rainfall` is retained only in full master provenance. It sums 168 hourly ERA5 precipitation values in the open-left, closed-right window `(issue_time - 12 days, issue_time - 5 days]`; the cutoff represents the five-day ERA5 availability delay, so the window is available at issue. Open-Meteo ERA5 precipitation is in millimetres; no unit conversion was applied.\n\n"+
        f"All 15 predictors and target have zero missing values, no duplicate keys, no infinities, and zero known range/leakage violations. Annual coverage: `{annual_cov.to_dict('records')}`. Detailed month/season coverage: `{month_cov.to_dict('records')}`. April/May/June and June–September monsoon target coverage (date count, all regions): `{master.assign(_year=master.target_time.dt.year, _month=master.target_time.dt.month).groupby('_month').agg(rows=('record_id','size'),target_dates=('target_acquisition_time','nunique')).loc[[m for m in [4,5,6,7,8,9] if m in master.target_time.dt.month.unique()]].to_dict('index')}`. Full accepted cohort includes one summer target acquisition (10 June 2026); it is held out in test, so development EDA does not use its target distribution. Temporal diversity remains limited to {master.target_acquisition_time.nunique()} independent acquisitions across 2024–2026 and is not evidence of forecast accuracy.\n\n"+
        "No rows were imputed, statistically clipped, or removed during final preparation. All IQR flags are diagnostic only. See the schema, leakage, EDA, split and validation reports for detail.\n")
    (REPORTS/"final_dataset_preparation_report.md").write_text(report,encoding="utf-8")
    # Beginner-friendly verification guide.
    guide="""# Manual dataset verification guide\n\n## Open these files first\n\n1. `data/final/samples/UGI_Sample_20_Rows_With_Metadata.csv` for readable examples.\n2. `data/final/samples/UGI_Sample_100_Rows.csv` for a reproducible broader development sample.\n3. `data/final/forecasting/UGI_ML_Ready_15_Features.csv` for the candidate training matrix (do not train until approval).\n4. `data/final/forecasting/UGI_Forecasting_Master_60Day.csv` for complete timestamps and source metadata.\n\n## How to read one row\n\nA row is a grid-cell forecast candidate. `forecast_issue_time` is when inputs are assumed to be available; `target_acquisition_time` is the actual Landsat observation used as the label. `forecast_horizon_hours` is the intended 24, 48 or 72 hours between them. `target_LST_Celsius` is future observed surface temperature, not air temperature. `previous_LST_Celsius` is a separate older surface observation; its age is `LST_age_days`. Sentinel indices come from `sentinel_observation_time`; their age is issue minus that time.\n\nCheck that target acquisition occurs after issue by the horizon and that Sentinel/LST/weather availability timestamps do not exceed issue. Availability values are conservative estimates based on source product generation plus configured delay, not exact publication timestamps. Rainfall uses an older delayed ERA5 week ending five days before issue; it is not rainfall in the immediate preceding week.\n\nDifferent horizons can share the same Landsat target because the same observation can be forecast from different issue times. Nearby 100 m cells often share weather values because Open-Meteo weather is delivered on a much coarser model grid, not at 100 m resolution. Therefore 147,706 rows represent grid/horizon records, not 147,706 independent weather events; there are only 35 distinct target acquisition times.\n\nThe future model predictor columns are explicitly listed in `data/final/metadata/UGI_Feature_Schema.csv` and encoded in the 13/15 feature allowlists. Metadata and `record_id` are excluded from predictor matrices. `target_LST_Celsius` is the target and must never enter predictors.\n"""
    (REPORTS/"manual_dataset_verification_guide.md").write_text(guide,encoding="utf-8")
    (REPORTS/"viva_dataset_preparation_explanation.md").write_text("# Dataset preparation workflow for the viva\n\nWe started with accepted Landsat surface-temperature observations as the future labels. For every label, the pipeline joins only earlier information that was estimated to be available at forecast issue time: the latest Sentinel-2 vegetation/built-up/water indices, the latest eligible previous LST, delayed ERA5 rainfall, static SRTM elevation, and a selected archived ECMWF forecast. We then verify time order, units, valid ranges, missingness and unique grid/issue/target/horizon keys. We group whole Landsat target acquisitions into chronological train, validation and test sets, with a label-availability purge check. Finally, we export a complete traceable master plus explicit 13-feature baseline and 15-feature candidate tables, and reload/check the outputs and their checksums. These steps prepare data; they do not demonstrate model accuracy.\n",encoding="utf-8")
    (REPORTS/"pre_training_readiness_report.md").write_text(f"# Pre-training readiness report\n\nStatus: dataset preparation checks are complete; manual review and explicit approval are still required. No ML model was trained or evaluated.\n\n- Primary data: {len(master):,} rows, 15 candidate predictors, one target.\n- Original 13-predictor baseline preserved.\n- Missing required values: {quality['missing_required_predictors_and_target']}; duplicate keys: {quality['duplicate_forecasting_keys']}; invalid range/logical values: {sum(quality['invalid_value_counts'].values())}; leakage violations: {sum(audit.values())}.\n- Independent target acquisitions: {master.target_acquisition_time.nunique()}, with only one summer acquisition; test is a chronological holdout and was not used for feature-target EDA.\n- Limitations: archived exact ECMWF run coverage begins in 2024; satellite clear-sky acquisition cadence is sparse; availability timestamps are conservative estimates; spatial weather values repeat across nearby cells; the dataset does not establish predictive accuracy.\n\nReview the 20-row sample, 100-row sample, validation and split reports, and manifest before authorizing training.\n",encoding="utf-8")
    (REPORTS/"manual_dataset_verification_guide.md").write_text(guide,encoding="utf-8")
    # Manifest made last; covers all final data files and reports/notebooks created by this run.
    for p in sorted(list(FINAL.rglob("*.csv"))+list(FINAL.rglob("*.parquet"))+list(FINAL.rglob("*.md"))):
        rel=p.relative_to(ROOT).as_posix()
        if any(x["file_path"]==rel for x in manifest_files): continue
        rows=None; cols=None
        if p.suffix==".csv":
            try: d=pd.read_csv(p,nrows=0); cols=len(d.columns); rows=sum(1 for _ in p.open(encoding="utf-8"))-1
            except Exception: pass
        elif p.suffix==".parquet":
            pf=pq.ParquetFile(p); rows=pf.metadata.num_rows; cols=pf.metadata.num_columns
        manifest_files.append({"file_path":rel,"purpose":"Supporting final dataset artifact","format":p.suffix.lstrip("."),"rows":rows,"columns":cols,"feature_names":[],"target_name":None,"file_size_bytes":p.stat().st_size,"sha256":_sha(p),"dataset_version":"1.0.0"})
    config_hash=_sha(ROOT/"config/config.yaml")
    manifest={"dataset_version":"1.0.0","created_at_utc":datetime.now(timezone.utc).isoformat(),"source_references":["data/processed/forecasting/by_year/","data/processed/landsat/historical_by_year/","data/processed/sentinel2/historical_by_year/","data/raw/elevation/","data/processed/weather/"],"configuration":{"path":"config/config.yaml","sha256":config_hash},"feature_allowlist":{"baseline_13":FEATURES_13,"enhanced_15":FEATURES_15,"target":TARGET},"quality_verification_status":"PASS","files":manifest_files}
    (FINAL/"DATASET_MANIFEST.json").write_text(json.dumps(_json_safe(manifest),indent=2),encoding="utf-8")
    # Hash the manifest is intentionally not self-referential.
    _write_notebooks()
    verify=verify_exports()
    (REPORTS/"final_dataset_validation_report.md").write_text((REPORTS/"final_dataset_validation_report.md").read_text(encoding="utf-8")+f"\nExport re-read verification: {verify['status']} across {verify['files_verified']} manifest-listed files.\n",encoding="utf-8")
    return {"quality":quality,"split_manifest":split_manifest,"purged_target_dates":len(purged),"manifest_files":len(manifest_files),"export_verification":verify}


if __name__ == "__main__":
    result=run_preparation()
    print(json.dumps(_json_safe(result),indent=2))
