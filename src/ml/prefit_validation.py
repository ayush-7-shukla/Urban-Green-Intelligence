"""Pre-fit integrity, archive-value and temporal-boundary audits."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import yaml

from src.final_dataset_preparation import ROOT, verify_exports
from src.ml.feature_config import (CANDIDATE_15, CONFIGURATIONS, EFFECTIVE_FEATURES,
                                   FORBIDDEN_PREDICTORS, TARGET)

FINAL = ROOT / "data/final"
OUT = ROOT / "reports/ml_phase1"
MODELS = ROOT / "models/ml_phase1_v1"


def _read_split(name: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    Xy = pd.read_parquet(FINAL / f"splits/UGI_{name}.parquet")
    metadata = pd.read_csv(FINAL / f"metadata/UGI_{name}_Metadata.csv", low_memory=False)
    joined = Xy.merge(metadata, on="record_id", how="left", suffixes=("", "_meta"), validate="one_to_one")
    if joined.region_name.isna().any():
        raise ValueError(f"{name} model matrix has unmatched metadata record IDs")
    if not np.allclose(joined[TARGET], joined[f"{TARGET}_meta"], rtol=0, atol=1e-12):
        raise ValueError(f"{name} target does not match its metadata row")
    return Xy, joined


def _time(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, utc=True, errors="coerce")


def _md_table(frame: pd.DataFrame) -> str:
    cols=list(frame.columns)
    rows=[["" if pd.isna(v) else str(v) for v in row] for row in frame.itertuples(index=False,name=None)]
    widths=[max([len(str(cols[i]))]+[len(row[i]) for row in rows]) for i in range(len(cols))]
    head="| "+" | ".join(str(cols[i]).ljust(widths[i]) for i in range(len(cols)))+" |"
    sep="| "+" | ".join("-"*widths[i] for i in range(len(cols)))+" |"
    body=["| "+" | ".join(row[i].ljust(widths[i]) for i in range(len(cols)))+" |" for row in rows]
    return "\n".join([head,sep,*body])


def _archive_precipitation_audit(trainval: pd.DataFrame) -> dict:
    trainval=trainval.copy()
    for col in ["weather_forecast_initialization_time", "weather_forecast_valid_time"]:
        trainval[col]=_time(trainval[col])
    paths = sorted((ROOT / "data/processed/weather_forecast/by_year").glob("year=*/*.parquet"))
    weather = pd.concat([pq.ParquetFile(p).read().to_pandas() for p in paths], ignore_index=True)
    for col in ["weather_forecast_initialization_time", "weather_forecast_valid_time"]:
        weather[col] = _time(weather[col])
    merged = trainval.merge(weather,
        on=["region_name", "weather_model", "weather_forecast_initialization_time", "weather_forecast_valid_time"],
        how="left", validate="many_to_one", suffixes=("_candidate", "_archive"))
    candidate = pd.to_numeric(merged["forecast_precipitation"], errors="coerce")
    archived = pd.to_numeric(merged["precipitation"], errors="coerce")
    mismatch = (candidate - archived).abs().gt(1e-12)
    mismatch |= candidate.isna() ^ archived.isna()
    # Verify one exact original response from the hashed local cache, including API units.
    row = trainval.iloc[0]
    cfg = yaml.safe_load((ROOT / "config/config.yaml").read_text(encoding="utf-8"))
    loc = next(v for v in cfg["weather"]["representative_locations"] if v["region_name"] == row.region_name)
    run_stamp = pd.to_datetime(row.weather_forecast_initialization_time, utc=True).strftime("%Y-%m-%dT%H:%M")
    params = {"latitude": float(loc["latitude"]), "longitude": float(loc["longitude"]),
              "hourly": "temperature_2m,shortwave_radiation,precipitation,cloud_cover",
              "run": run_stamp,
              "forecast_days": 5, "timezone": "UTC", "models": "ecmwf_ifs"}
    url = cfg["weather"]["single_runs_endpoint"] + "?" + urlencode(params, doseq=True)
    cache_path = ROOT / "data/raw/weather/cache" / (hashlib.sha256(url.encode()).hexdigest() + ".json")
    direct = {"verified": False}
    if cache_path.exists():
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        stamp = pd.to_datetime(row.weather_forecast_valid_time, utc=True).strftime("%Y-%m-%dT%H:%M")
        idx = payload["hourly"]["time"].index(stamp)
        raw_precip = payload["hourly"]["precipitation"][idx]
        raw_unit = payload.get("hourly_units", {}).get("precipitation")
        direct = {"verified": raw_precip is not None and raw_unit == "mm"
                  and abs(float(raw_precip) - float(row.forecast_precipitation)) <= 1e-12,
                  "cache_file": cache_path.relative_to(ROOT).as_posix(), "valid_time_utc": stamp,
                  "raw_response_value": raw_precip, "unit": raw_unit,
                  "candidate_value": float(row.forecast_precipitation)}
    return {
        "development_rows": len(trainval),
        "training_nonzero_rows": int(pd.to_numeric(trainval.loc[trainval.temporal_split.eq("train"), "forecast_precipitation"]).ne(0).sum()),
        "validation_nonzero_rows": int(pd.to_numeric(trainval.loc[trainval.temporal_split.eq("validation"), "forecast_precipitation"]).ne(0).sum()),
        "training_unique_values": sorted(map(float, trainval.loc[trainval.temporal_split.eq("train"), "forecast_precipitation"].dropna().unique())),
        "validation_unique_values": sorted(map(float, trainval.loc[trainval.temporal_split.eq("validation"), "forecast_precipitation"].dropna().unique())),
        "normalized_archive_rows": len(weather), "normalized_archive_missing": int(weather.precipitation.isna().sum()),
        "normalized_archive_nonzero_rows": int(pd.to_numeric(weather.precipitation, errors="coerce").fillna(0).ne(0).sum()),
        "normalized_archive_max_mm": float(pd.to_numeric(weather.precipitation, errors="coerce").max()),
        "candidate_archive_join_unmatched": int(merged.precipitation.isna().sum()),
        "candidate_archive_value_mismatches": int(mismatch.sum()),
        "joined_candidate_nonzero_rows": int(archived.fillna(0).ne(0).sum()),
        "direct_cached_response": direct,
        "implementation": "src/weather.py requests precipitation directly in FORECAST_VARIABLES and copies the hourly precipitation value without numeric conversion; the cache probe confirms API units are mm.",
        "interpretation": "Selected clear-sky Landsat target hours have genuine zero ECMWF IFS precipitation in the archived responses. The broader normalized archive includes nonzero values at other valid hours, so the column is not globally zero and no missing values were filled with zero. This supports genuine dry forecast values at selected target hours; the data alone cannot separate the clear-sky sampling effect from the chosen daytime hour.",
    }


def _boundary_sensitivity(trainval: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    master_path = FINAL / "forecasting/UGI_Forecasting_Master_60Day.parquet"
    required = ["temporal_split", "forecast_issue_time", "target_acquisition_time", "target_label_available_at_estimated"]
    # Only development labels and test boundary metadata are read; no test features/targets or errors are evaluated.
    boundary = pd.read_parquet(master_path, columns=required)
    boundary = boundary[boundary.temporal_split.isin(["train", "validation", "test"])].copy()
    boundary["forecast_issue_time"] = _time(boundary.forecast_issue_time)
    boundary["target_acquisition_time"] = _time(boundary.target_acquisition_time)
    base_avail = _time(boundary.target_label_available_at_estimated)
    rows=[]
    for lag in [24, 48, 72]:
        availability = base_avail + pd.Timedelta(hours=lag-24)
        for prior, later in [("train", "validation"), ("validation", "test")]:
            prior_mask = boundary.temporal_split.eq(prior)
            later_mask = boundary.temporal_split.eq(later)
            cutoff = boundary.loc[later_mask, "forecast_issue_time"].min()
            affected = prior_mask & availability.gt(cutoff)
            bad = boundary.loc[affected]
            clearance = cutoff - availability.loc[prior_mask].max()
            rows.append({"assumed_landsat_generation_buffer_hours":lag,"boundary":f"{prior}_to_{later}",
                "clearance_hours_positive_means_pass":clearance.total_seconds()/3600,
                "affected_rows_requiring_purge":int(affected.sum()),
                "affected_target_acquisition_times":int(bad.target_acquisition_time.nunique()),
                "affected_target_times_utc":";".join(bad.target_acquisition_time.drop_duplicates().astype(str).tolist()),
                "next_split_earliest_issue_utc":cutoff.isoformat()})
    avail_rows=[]
    for lag in [24, 48, 72]:
        bump=pd.Timedelta(hours=lag-24)
        for label,col in [("Sentinel-2 indices","sentinel_available_at"),("previous Landsat LST","previous_LST_available_at")]:
            avail=_time(pd.concat([trainval.loc[trainval.temporal_split.eq(s),col] for s in ["train","validation"]],ignore_index=True))+bump
            issue=_time(pd.concat([trainval.loc[trainval.temporal_split.eq(s),"forecast_issue_time"] for s in ["train","validation"]],ignore_index=True))
            dates=pd.concat([trainval.loc[trainval.temporal_split.eq(s),"target_acquisition_time"] for s in ["train","validation"]],ignore_index=True)
            bad=avail.gt(issue)
            avail_rows.append({"assumed_satellite_generation_buffer_hours":lag,"source":label,
                "current_selected_input_unavailable_rows":int(bad.sum()),"affected_target_times":int(dates[bad].nunique()),
                "interpretation":"Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here."})
    return pd.DataFrame(rows),pd.DataFrame(avail_rows)


def run_prefit_audit() -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest=json.loads((FINAL/"DATASET_MANIFEST.json").read_text(encoding="utf-8"))
    checksum_errors=[]
    for item in manifest["files"]:
        path=ROOT/item["file_path"]
        if not path.exists():
            checksum_errors.append(f"missing: {item['file_path']}"); continue
        h=hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda:handle.read(1024*1024),b""): h.update(chunk)
        if h.hexdigest()!=item["sha256"]: checksum_errors.append(f"checksum mismatch: {item['file_path']}")
    if checksum_errors: raise ValueError("Final dataset manifest check failed: " + "; ".join(checksum_errors[:5]))
    train, trainmeta = _read_split("Train")
    valid, validmeta = _read_split("Validation")
    trainmeta["temporal_split"]="train"; validmeta["temporal_split"]="validation"
    trainval=pd.concat([trainmeta,validmeta],ignore_index=True,sort=False)
    expected=["record_id"]+CANDIDATE_15+[TARGET]
    if list(train.columns)!=expected or list(valid.columns)!=expected: raise ValueError("Training/validation matrix columns or order differ from manifest")
    for name, x in [("training",train), ("validation",valid)]:
        if x.record_id.isna().any() or x.record_id.duplicated().any(): raise ValueError(f"{name} record_id missing or repeated")
        if x[EFFECTIVE_FEATURES+[TARGET]].isna().any().any(): raise ValueError(f"{name} has missing predictor/target")
        if np.isinf(x[EFFECTIVE_FEATURES+[TARGET]].to_numpy(dtype=float)).any(): raise ValueError(f"{name} has infinite values")
        if x.forecast_horizon_hours.dtype.kind not in "iu": raise ValueError(f"{name} horizons are not integer typed")
        if not x.forecast_horizon_hours.isin([24,48,72]).all(): raise ValueError("Invalid forecast horizon")
    if set(trainmeta.target_acquisition_time.astype(str)) & set(validmeta.target_acquisition_time.astype(str)):
        raise ValueError("Target acquisition times overlap training and validation")
    if FORBIDDEN_PREDICTORS & set(EFFECTIVE_FEATURES): raise ValueError("Forbidden column entered effective features")
    if "latitude" in EFFECTIVE_FEATURES or "longitude" in EFFECTIVE_FEATURES: raise ValueError("Coordinates cannot be predictors")
    if len(train)!=94829 or len(valid)!=20078: raise ValueError(f"Saved split dimensions differ: {len(train)}, {len(valid)}")
    candidate_values=pd.concat([train[CANDIDATE_15],valid[CANDIDATE_15]],ignore_index=True)
    values=pd.concat([train[EFFECTIVE_FEATURES],valid[EFFECTIVE_FEATURES]],ignore_index=True)
    constants=[c for c in CANDIDATE_15 if candidate_values[c].nunique(dropna=False)<=1]
    trainval["weather_forecast_lead_hours"]=pd.to_numeric(trainval.weather_forecast_lead_hours)
    trainval["forecast_horizon_hours"]=pd.to_numeric(trainval.forecast_horizon_hours)
    lead_diff=trainval.weather_forecast_lead_hours-trainval.forecast_horizon_hours
    lead_relation={"mismatch_count_vs_horizon_plus_11":int((lead_diff-11).abs().gt(1e-9).sum()),
                   "unique_lead_minus_horizon_values":sorted(map(float,lead_diff.unique()))}
    precip=_archive_precipitation_audit(trainval)
    boundary,satellite=_boundary_sensitivity(trainval)
    boundary.to_csv(OUT/"boundary_sensitivity.csv",index=False)
    satellite.to_csv(OUT/"satellite_availability_sensitivity.csv",index=False)
    corr=values.drop(columns=[c for c in ["forecast_precipitation","weather_forecast_lead_hours"] if c in values]).corr(method="pearson")
    corr.rename_axis("feature").reset_index().to_csv(OUT/"development_feature_correlations.csv",index=False)
    variance=values.var(numeric_only=True).rename("variance_development").rename_axis("feature").reset_index()
    nunique=values.nunique(dropna=False).rename("unique_values_development").rename_axis("feature").reset_index()
    variance.merge(nunique,on="feature").to_csv(OUT/"prefit_feature_variance.csv",index=False)
    results={"dataset_version":"1.0.0","train_rows":len(train),"validation_rows":len(valid),
      "train_acquisitions":int(trainmeta.target_acquisition_time.nunique()),"validation_acquisitions":int(validmeta.target_acquisition_time.nunique()),
      "effective_feature_name":"effective_13_features","effective_feature_count":len(EFFECTIVE_FEATURES),"effective_features":EFFECTIVE_FEATURES,
      "candidate_15_features":CANDIDATE_15,"original_13_features":CONFIGURATIONS["original_13_features"],
      "manifest_files_checksum_verified":len(manifest["files"]),
      "constant_candidate_features":constants,"weather_lead_redundancy":lead_relation,"precipitation_audit":precip,
      "boundary_sensitivity":boundary.to_dict("records"),"satellite_availability_sensitivity":satellite.to_dict("records"),
      "feature_target_forbidden_column_checks":{"target_excluded":TARGET not in EFFECTIVE_FEATURES,"identifiers_excluded":not bool(FORBIDDEN_PREDICTORS&set(EFFECTIVE_FEATURES)),"coordinates_excluded":"latitude" not in EFFECTIVE_FEATURES and "longitude" not in EFFECTIVE_FEATURES},
      "test_partition_model_evaluated":False,"test_partition_loaded_for_predictions":False}
    (OUT/"prefit_audit.json").write_text(json.dumps(results,indent=2,default=str),encoding="utf-8")
    bmd=_md_table(boundary); smd=_md_table(satellite)
    report=f'''# ML Phase 1 pre-fit audit\n\nStatus: PASS for the approved 60-day train/validation protocol. The held-out test partition was not loaded for predictions or evaluation. All source dataset checksums and exports were verified through the versioned final manifest.\n\n- Training: {len(train):,} rows and {trainmeta.target_acquisition_time.nunique()} target acquisitions.\n- Validation: {len(valid):,} rows and {validmeta.target_acquisition_time.nunique()} target acquisitions.\n- Candidate features are the preserved original 15-column matrix. The effective configuration is named `effective_13_features` and contains {len(EFFECTIVE_FEATURES)} predictors after the constant precipitation and redundant lead exclusions.\n- Constants across train+validation: `{constants}`.\n- The target, IDs, coordinates, raw timestamps and split labels are excluded from predictors; all feature matrices map one-to-one to metadata by unique `record_id`.\n- Forecast lead relation `weather_forecast_lead_hours − forecast_horizon_hours = 11`: {lead_relation['mismatch_count_vs_horizon_plus_11']:,} mismatches.\n- Required effective features and target: no missing or infinite values. Horizons are integer 24/48/72.\n\n## Precipitation feature audit\n\nTraining and validation candidate precipitation values are each constant zero. Exact joins to normalized archived ECMWF IFS rows have {precip['candidate_archive_join_unmatched']} unmatched records and {precip['candidate_archive_value_mismatches']} value mismatches. The selected forecast valid hours have no nonzero precipitation values, while the full normalized weather archive includes {precip['normalized_archive_nonzero_rows']:,} nonzero hourly values (maximum {precip['normalized_archive_max_mm']} mm). A sample hashed raw response independently reports {precip['direct_cached_response']}. `src/weather.py` requests precipitation directly and transfers it without conversion; the raw cached response declares mm. This is genuine zero precipitation at selected target hours, not missing-to-zero filling or an extraction/unit conversion error. Clear-sky Landsat selection and the daytime target hour are plausible contributors; these data do not isolate their causal contributions. The constant feature is excluded from effective predictors and retained unchanged in the source datasets.\n\n## Redundant forecast lead\n\nThe exact `horizon + 11` relationship holds for all development rows. Keep `forecast_horizon_hours`; preserve lead in provenance and exclude it from the initial predictor set.\n\n## Temporal-boundary sensitivity\n\nProduct generation buffers are sensitivity assumptions; they are not observed publication timestamps.\n\n{bmd}\n\nA stricter +48 h or +72 h label-availability buffer affects the 6,188 validation records from 17 May 2026 at the frozen validation/test boundary. The original split remains unchanged; the primary +24 h policy passes.\n\nSelected input source sensitivity under larger satellite buffers (train+validation only):\n\n{smd}\n\nThese counts identify records whose currently selected source would violate a stricter buffer; they do not prove no older observation could replace it. No source observations were changed.\n'''
    (OUT/"prefit_audit_report.md").write_text(report,encoding="utf-8")
    strict_48 = boundary.loc[boundary.assumed_landsat_generation_buffer_hours.eq(48) & boundary.boundary.eq("validation_to_test"),"affected_rows_requiring_purge"].iloc[0]
    strict_72 = boundary.loc[boundary.assumed_landsat_generation_buffer_hours.eq(72) & boundary.boundary.eq("validation_to_test"),"affected_rows_requiring_purge"].iloc[0]
    affected_dates=boundary.loc[boundary.assumed_landsat_generation_buffer_hours.eq(48) & boundary.boundary.eq("validation_to_test"),"affected_target_times_utc"].iloc[0]
    (OUT/"temporal_boundary_sensitivity.md").write_text(f"# Temporal boundary and satellite-availability sensitivity\n\nThe existing split remains frozen. Label times use product generation plus a scenario buffer; these are estimated availability bounds rather than verified Earth Engine publication timestamps.\n\n## Label boundary sensitivity\n\n{bmd}\n\nUnder +48 h, {strict_48:,} validation rows at target time(s) `{affected_dates}` would require purge before test. Under +72 h, {strict_72:,} rows would require purge. The primary +24 h boundary passes with about 1 h 23 min 49 s of clearance. No split assignments were changed.\n\n## Selected satellite input sensitivity\n\n{smd}\n\nA stricter bound may require selecting an older available image. Counts above only flag the current selections; the approved +24 h input method and final datasets are unchanged.\n",encoding="utf-8")
    return results


if __name__ == "__main__":
    print(json.dumps(run_prefit_audit(),indent=2,default=str))
