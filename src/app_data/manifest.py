"""Checksum and schema manifest for generated application data only."""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from src.app_data.common import *


def _classification(rel:str):
    p=Path(rel)
    if rel.startswith("geometry/"): return "geometry"
    if rel.startswith("forecasting/"): return "archived validation prediction" if "prediction" in rel or "map" in rel else "availability metadata"
    if rel.startswith("vegetation/") or rel.startswith("historical/vegetation"): return "historical observation"
    if rel.startswith("historical/lst"): return "historical observation"
    if rel.startswith("models/"): return "model metric or registry metadata"
    if rel.startswith("overview/"): return "metadata"
    if rel.startswith("charts/"): return "chart-ready data"
    if rel.startswith("samples/"): return "human verification sample"
    return "metadata"

def _time_region_metadata(path:Path,fmt:str,schema):
    dates=None;regions=None
    time_cols=[c for c in ["target_acquisition_time","target_acquisition_time_utc","target_time","forecast_issue_time","acquisition_time_utc","observation_date"] if c in (schema or [])]
    region_cols=[c for c in ["region_name","region"] if c in (schema or [])]
    try:
        if fmt=="parquet" and (time_cols or region_cols):
            cols=list(dict.fromkeys(time_cols[:1]+region_cols[:1]+[c for c in ["year","month"] if c in (schema or [])]));d=pq.ParquetFile(path).read(columns=cols).to_pandas()
        elif fmt=="csv" and (time_cols or region_cols):
            cols=list(dict.fromkeys(time_cols[:1]+region_cols[:1]+[c for c in ["year","month"] if c in (schema or [])]));d=pd.read_csv(path,usecols=cols)
        else: d=None
        if d is not None and time_cols:
            ts=pd.to_datetime(d[time_cols[0]],utc=True,errors="coerce").dropna()
            if len(ts): dates={"start_utc":ts.min().isoformat(),"end_utc":ts.max().isoformat()}
        elif d is not None and "year" in d.columns:
            periods=pd.to_numeric(d.year,errors="coerce").dropna().astype(int)
            if len(periods):
                if "month" in d.columns:
                    months=pd.to_numeric(d.month,errors="coerce"); valid=d.loc[months.between(1,12),["year","month"]].copy()
                    if len(valid):
                        ix=valid[["year","month"]].astype(int).sort_values(["year","month"])
                        dates={"start_utc":f"{int(ix.iloc[0].year):04d}-{int(ix.iloc[0].month):02d}","end_utc":f"{int(ix.iloc[-1].year):04d}-{int(ix.iloc[-1].month):02d}"}
                else: dates={"start_utc":f"{int(periods.min()):04d}","end_utc":f"{int(periods.max()):04d}"}
        if d is not None and region_cols:
            regions=sorted(d[region_cols[0]].dropna().astype(str).str.replace("_"," ",regex=False).unique().tolist())
    except Exception:
        pass
    if fmt in {"json","geojson"}:
        try:
            obj=json.loads(path.read_text(encoding="utf-8")); vals=[]; found_regions=set()
            def walk(o):
                if isinstance(o,dict):
                    for k,v in o.items():
                        if k in {"target_acquisition_time_utc","target_acquisition_time","target_time","forecast_issue_time_utc","forecast_issue_time","observation_date","date","acquisition_time_utc"} and isinstance(v,str): vals.append(v)
                        if k in {"region_name","region","name"} and isinstance(v,str) and v.replace("_"," ") in REGIONS: found_regions.add(v.replace("_"," "))
                        if k in {"available_regions","region_names"} and isinstance(v,list): found_regions.update(str(x).replace("_"," ") for x in v if str(x).replace("_"," ") in REGIONS)
                        walk(v)
                elif isinstance(o,list):
                    for x in o: walk(x)
            walk(obj)
            if found_regions: regions=sorted(found_regions)
            if isinstance(obj,dict):
                if obj.get("type")=="FeatureCollection":
                    props=[f.get("properties",{}) for f in obj.get("features",[]) if f.get("properties")]
                    if props and regions is None:
                        regions=sorted({str(x.get("region_name",x.get("name",""))).replace("_"," ") for x in props if x.get("region_name",x.get("name"))})
            if vals:
                ts=pd.to_datetime(vals,utc=True,errors="coerce").dropna()
                if len(ts): dates={"start_utc":ts.min().isoformat(),"end_utc":ts.max().isoformat()}
        except Exception: pass
    return dates,regions

def _date_fallback(rel:str,contains:bool):
    if contains and (rel.startswith("models/") or rel.startswith("charts/") or rel.startswith("samples/model_comparison")):
        d=pd.read_csv(ROOT/"data/final/splits/UGI_Split_Manifest.csv",usecols=["split","first_target","last_target"])
        row=d.loc[d.split.eq("validation")].iloc[0]
        return {"start_utc":pd.Timestamp(row.first_target).tz_convert("UTC").isoformat(),"end_utc":pd.Timestamp(row.last_target).tz_convert("UTC").isoformat(),"cohort":"external validation development cohort"}
    if rel.startswith("vegetation/regional_summary") or rel.startswith("charts/regional_vegetation"):
        p=ROOT/"data/app/v1/vegetation/available_dates.json"
        obj=json.loads(p.read_text(encoding="utf-8"));vals=[x for x in obj.get("dates",[]) if isinstance(x,str)]
        if vals:
            ts=pd.to_datetime(vals,utc=True,errors="coerce").dropna()
            if len(ts):return {"start_utc":ts.min().isoformat(),"end_utc":ts.max().isoformat(),"source":"accepted Sentinel-2 date metadata"}
    return {"status":"not time-indexed (static metadata or no single date range)"}

def _contains_validation(rel:str):
    return (rel.startswith("forecasting/archived_validation") or rel.startswith("historical/lst") or
      rel.startswith("models/model_comparison") or rel.startswith("models/phase1_vs_phase2") or
      rel.startswith("models/horizon_metrics") or rel.startswith("models/region_metrics") or
      rel.startswith("models/acquisition_metrics") or rel.startswith("models/training_validation") or
      rel.startswith("charts/model_") or rel.startswith("charts/phase1_vs") or rel.startswith("charts/training_vs") or
      rel.startswith("charts/horizon") or rel.startswith("charts/region_model") or rel.startswith("charts/acquisition") or
      rel.startswith("charts/actual_vs") or rel.startswith("charts/residual") or rel.startswith("samples/model_comparison") or rel.startswith("samples/region_summary") or rel.startswith("samples/grid_inspection") or rel.startswith("samples/map_response") or rel.startswith("overview/dashboard_summary"))

def build_manifest(cutoff):
    records=[]
    for p in sorted(APP.rglob("*")):
        if not p.is_file() or p.name=="APP_DATA_MANIFEST.json" or p.suffix==".tmp": continue
        rel=p.relative_to(APP).as_posix(); fmt=p.suffix.lstrip(".").lower() or "unknown"
        schema=None; count=None; dates=None; regions=None; contains=False
        if fmt=="parquet":
            pf=pq.ParquetFile(p); schema=pf.schema.names; count=pf.metadata.num_rows
            if rel.startswith("forecasting/"): contains=True
        elif fmt=="csv":
            df=pd.read_csv(p,nrows=0);schema=list(df.columns)
            with p.open("rb") as f: count=max(0,sum(1 for _ in f)-1)
            if rel.startswith("forecasting/") or rel.startswith("historical/lst"): contains=True
        elif fmt in {"json","geojson"}:
            obj=json.loads(p.read_text(encoding="utf-8"));
            if isinstance(obj,dict) and obj.get("type")=="FeatureCollection": count=len(obj.get("features",[]));schema=sorted({k for f in obj.get("features",[]) for k in (f.get("properties") or {})})
            elif isinstance(obj,list): count=len(obj);schema=sorted(obj[0].keys()) if obj and isinstance(obj[0],dict) else None
            elif isinstance(obj,dict): schema=list(obj.keys());count=len(obj.get("records",obj.get("dates",obj.get("combinations",[])))) if isinstance(obj.get("records",obj.get("dates",obj.get("combinations",[]))),list) else None
            if rel.startswith("forecasting/") or rel.startswith("historical/lst"): contains=True
        if rel.startswith("forecasting/") and "archived_validation" in rel: contains=True
        dates,regions=_time_region_metadata(p,fmt,schema)
        contains=contains or _contains_validation(rel)
        if dates is None: dates=_date_fallback(rel,contains)
        if regions is None: regions=REGIONS
        source=("projects/subtle-osprey-517216-v7/assets/Dehradun_Grid_100m" if rel=="geometry/grid_100m.geojson" else ("projects/subtle-osprey-517216-v7/assets/Dehradun_Study_Regions" if rel=="geometry/study_regions.geojson" else ("data/predictions/ml_phase2/validation/UGI_All_Model_Validation_Predictions_Long.csv" if rel.startswith("forecasting/") else ("data/processed/sentinel2/historical_by_year/" if rel.startswith("vegetation/") or "vegetation" in rel else ("data/processed/landsat/historical_by_year/" if rel.startswith("historical/lst") else "Phase 1/2 verified artifacts or existing grid metadata")))))
        records.append({"relative_path":rel,"format":fmt,"file_size_bytes":p.stat().st_size,"sha256":sha256_file(p),"record_or_feature_count":count,"schema":schema,
          "source":source,"transformation":"Application Phase 1A. Forecasts and joins use record_id/grid_id; historical observations use accepted annual sources with a cutoff at the start of the first locked-test target date. See reports/app_phase1a/.","date_range_utc":dates,"region_coverage":regions,
          "data_classification":_classification(rel),"contains_actual_validation_outcomes":contains,"test_isolation_status":f"Test rows not opened; application historical cutoff is exclusive at {cutoff.isoformat()}." if contains else "No test data included.",
          "generated_at_utc":pd.Timestamp.now(tz="UTC").isoformat(),"app_data_version":APP_VERSION})
    obj={"app_data_version":APP_VERSION,"generated_at_utc":pd.Timestamp.now(tz="UTC").isoformat(),"root":"data/app/v1/","artifact_count":len(records),"manifest_excludes_own_checksum":True,"test_isolation":"Locked test rows and targets were not opened or included.","artifacts":records}
    atomic_json(APP/"APP_DATA_MANIFEST.json",obj)
    return obj
