"""Expanding-window folds with acquisition-level label-availability purging."""
from __future__ import annotations
import pandas as pd

DEFAULT_BLOCKS=((9,13),(13,17),(17,21))
REQUIRED_COLUMNS={"record_id","target_acquisition_time","forecast_issue_time","target_label_available_at_estimated"}

def build_rolling_folds(metadata: pd.DataFrame, blocks=DEFAULT_BLOCKS):
    missing=REQUIRED_COLUMNS-set(metadata.columns)
    if missing: raise ValueError(f"Temporal fold metadata missing {sorted(missing)}")
    m=metadata.copy()
    for col in ["target_acquisition_time","forecast_issue_time","target_label_available_at_estimated"]:
        m[col]=pd.to_datetime(m[col],utc=True,errors="coerce")
    if m[list(REQUIRED_COLUMNS)].isna().any().any(): raise ValueError("Required temporal fold metadata contains null/invalid values")
    if m.record_id.duplicated().any(): raise ValueError("record_id must be unique in training metadata")
    acqs=sorted(m.target_acquisition_time.unique())
    folds=[]
    for n,(start,end) in enumerate(blocks,1):
        if not (0<start<end<=len(acqs)): raise ValueError(f"Invalid fold block {(start,end)} for {len(acqs)} acquisitions")
        val_acqs=[pd.Timestamp(x) for x in acqs[start:end]]
        earliest_issue=m[m.target_acquisition_time.isin(val_acqs)].forecast_issue_time.min()
        candidate=m[m.target_acquisition_time.lt(pd.Timestamp(acqs[start]))]
        group_availability=candidate.groupby("target_acquisition_time").target_label_available_at_estimated.max()
        eligible=group_availability[group_availability.le(earliest_issue)].index
        purged=group_availability[group_availability.gt(earliest_issue)].index
        tr=candidate[candidate.target_acquisition_time.isin(eligible)]
        va=m[m.target_acquisition_time.isin(val_acqs)]
        if tr.empty or va.empty: raise ValueError(f"Fold {n} is empty after availability purging")
        if tr.target_acquisition_time.max()>=va.target_acquisition_time.min(): raise AssertionError("Future acquisition entered fold training")
        if tr.target_label_available_at_estimated.max()>earliest_issue: raise AssertionError("Training label is unavailable at fold issue time")
        fold={"fold_id":f"fold_{n}","train_record_ids":tr.record_id.tolist(),"validation_record_ids":va.record_id.tolist(),
              "train_acquisition_times":sorted(tr.target_acquisition_time.unique()),"validation_acquisition_times":val_acqs,
              "purged_acquisition_times":[pd.Timestamp(x) for x in purged],"purged_record_ids":candidate[candidate.target_acquisition_time.isin(purged)].record_id.tolist(),
              "latest_train_label_available_at":tr.target_label_available_at_estimated.max(),"earliest_validation_issue_time":earliest_issue,
              "clearance_hours":(earliest_issue-tr.target_label_available_at_estimated.max()).total_seconds()/3600,
              "leakage_check_pass":True}
        folds.append(fold)
    return folds

def fold_manifest_frame(folds):
    return pd.DataFrame([{"fold_id":f["fold_id"],"training_acquisition_dates":";".join(pd.Timestamp(x).isoformat() for x in f["train_acquisition_times"]),
      "validation_acquisition_dates":";".join(pd.Timestamp(x).isoformat() for x in f["validation_acquisition_times"]),
      "training_rows":len(f["train_record_ids"]),"validation_rows":len(f["validation_record_ids"]),
      "purged_acquisitions":";".join(pd.Timestamp(x).isoformat() for x in f["purged_acquisition_times"]),
      "purged_rows":len(f["purged_record_ids"]),"latest_estimated_training_label_availability":f["latest_train_label_available_at"],
      "earliest_validation_forecast_issue":f["earliest_validation_issue_time"],"temporal_clearance_hours":f["clearance_hours"],
      "leakage_check_pass":f["leakage_check_pass"]} for f in folds])
