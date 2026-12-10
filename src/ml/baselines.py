"""Persistence and issue-time-safe, fixed-reference Landsat climatology baselines."""
from __future__ import annotations

from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq

from src.final_dataset_preparation import ROOT

MIN_COUNTS={"grid_month":3,"grid_season":3,"region_month":10,"region_season":15,"global_month":30,"global_season":50}
SEASON_MAP={12:"winter",1:"winter",2:"winter",3:"spring",4:"spring",5:"spring",6:"summer",7:"summer",8:"summer",9:"autumn",10:"autumn",11:"autumn"}


def persistence(frame: pd.DataFrame) -> pd.Series:
    return pd.to_numeric(frame["previous_LST_Celsius"],errors="coerce").rename("predicted_LST_Celsius")


def build_climatology_reference(cutoff: pd.Timestamp) -> tuple[pd.DataFrame,pd.DataFrame]:
    """Fixed reference: only source LST whose generation+24h availability precedes cutoff."""
    parts=[]
    for p in sorted((ROOT/"data/processed/landsat/historical_by_year").glob("year=*/landsat_*_clean.parquet")):
        parts.append(pq.ParquetFile(p).read(columns=["grid_id","region_name","acquisition_time_utc","product_generated_ms","LST_Celsius","quality_pass"]).to_pandas())
    hist=pd.concat(parts,ignore_index=True)
    hist=hist[hist.quality_pass.fillna(False)].copy()
    hist["acquisition_time"]=pd.to_datetime(pd.to_numeric(hist.acquisition_time_utc,errors="coerce"),unit="ms",utc=True,errors="coerce")
    generated=pd.to_datetime(pd.to_numeric(hist.product_generated_ms,errors="coerce"),unit="ms",utc=True,errors="coerce")
    hist["estimated_available_at"]=generated+pd.Timedelta(hours=24)
    cutoff=pd.to_datetime(cutoff,utc=True)
    hist=hist[hist.acquisition_time.le(cutoff)&hist.estimated_available_at.le(cutoff)&hist.LST_Celsius.notna()]
    hist["month"]=hist.acquisition_time.dt.tz_convert("Asia/Kolkata").dt.month.astype(int)
    hist["season"]=hist.month.map(SEASON_MAP)
    # Collapse repeated rows for the same grid and exact acquisition timestamp before counting references.
    hist=(hist.groupby(["grid_id","region_name","acquisition_time","month","season"],as_index=False)
          .agg(LST_Celsius=("LST_Celsius","median"),estimated_available_at=("estimated_available_at","max")))
    specs=[("grid_month",["grid_id","month"],MIN_COUNTS["grid_month"]),
           ("grid_season",["grid_id","season"],MIN_COUNTS["grid_season"]),
           ("region_month",["region_name","month"],MIN_COUNTS["region_month"]),
           ("region_season",["region_name","season"],MIN_COUNTS["region_season"]),
           ("global_month",["month"],MIN_COUNTS["global_month"]),
           ("global_season",["season"],MIN_COUNTS["global_season"])]
    refs=[]
    for level,keys,min_count in specs:
        ref=(hist.groupby(keys,dropna=False).agg(reference_median_LST_Celsius=("LST_Celsius","median"),
            historical_observation_count=("acquisition_time","nunique"),
            latest_reference_acquisition_time=("acquisition_time","max"),
            latest_reference_available_at=("estimated_available_at","max")).reset_index())
        ref=ref[ref.historical_observation_count.ge(min_count)].copy()
        ref.insert(0,"reference_level",level); ref["minimum_observations_required"]=min_count
        ref["reference_cutoff_issue_time_utc"]=cutoff
        refs.append(ref)
    return hist,pd.concat(refs,ignore_index=True,sort=False)


def predict_climatology(records: pd.DataFrame, references: pd.DataFrame) -> pd.DataFrame:
    maps={}
    for level,keys,_ in [("grid_month",["grid_id","month"],0),("grid_season",["grid_id","season"],0),
                          ("region_month",["region_name","month"],0),("region_season",["region_name","season"],0),
                          ("global_month",["month"],0),("global_season",["season"],0)]:
        table=references[references.reference_level.eq(level)]
        maps[level]={tuple(row[k] for k in keys):(float(row.reference_median_LST_Celsius),int(row.historical_observation_count)) for _,row in table.iterrows()}
    output=[]
    for r in records.itertuples(index=False):
        month=int(r.month); season=SEASON_MAP[month]
        trials=[("grid_month",(r.grid_id,month)),("grid_season",(r.grid_id,season)),
                ("region_month",(r.region_name,month)),("region_season",(r.region_name,season)),
                ("global_month",(month,)),("global_season",(season,))]
        found=next(((level,*maps[level][key]) for level,key in trials if key in maps[level]),None)
        output.append({"record_id":r.record_id,"predicted_LST_Celsius":found[1] if found else None,
                       "climatology_reference_level":found[0] if found else "unavailable",
                       "climatology_historical_observation_count":found[2] if found else 0})
    return pd.DataFrame(output)
