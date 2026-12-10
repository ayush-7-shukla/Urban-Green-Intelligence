from fastapi import APIRouter, Depends, Query
import pandas as pd
from ..dependencies import get_store
from ..store import DataStore, INDEXES
from ..utils.serialization import envelope, json_safe
from ..errors import APIError

router=APIRouter(prefix="/vegetation",tags=["Vegetation"])

@router.get("/availability")
def availability(region:str|None=None,store:DataStore=Depends(get_store)):
    reg=store.normalize_region(region)["region_name"] if region else None
    if reg:
        frame=store.history_frame("vegetation","acquisition")
        frame=frame.loc[frame.region_name==reg]
        out=[{"observation_date":str(r.observation_date),"region_name":reg,"accepted_grid_cells":int(r.accepted_grid_cells) if pd.notna(r.accepted_grid_cells) else None,"coverage_pct":float(r.coverage_pct) if pd.notna(r.coverage_pct) else None} for r in frame.itertuples()]
    else:
        out=[{**d,"observation_date":str(d["observation_date"])} for d in store.vegetation_dates()]
    return envelope(out,{"count":len(out),"source":"accepted Sentinel-2 date catalog","cutoff_exclusive_utc":"2026-05-25T00:00:00Z"})

@router.get("/map")
def vegetation_map(region:str,observation_date:str,index:str=Query("NDVI"),store:DataStore=Depends(get_store)):
    region_meta=store.normalize_region(region)
    index=index.upper()
    if index not in INDEXES: raise APIError(400,"INVALID_INDEX","Index must be NDVI, NDBI, or NDWI.")
    try: date=pd.Timestamp(observation_date).date()
    except Exception: raise APIError(400,"INVALID_DATE","Observation date must use YYYY-MM-DD.")
    if date.isoformat()!=observation_date: raise APIError(400,"INVALID_DATE","Observation date must use YYYY-MM-DD.")
    yr=store.vegetation_year(date.year)
    if yr.empty: raise APIError(404,"OBSERVATION_NOT_AVAILABLE","No accepted Sentinel-2 observations exist for the requested date.")
    d=yr.loc[(yr.observation_date.dt.date==date)&(yr.region_name==region_meta["region_name"])].copy()
    if d.empty: raise APIError(404,"OBSERVATION_NOT_AVAILABLE","No accepted Sentinel-2 observations exist for the requested region and date.")
    cells=[{"grid_id":str(r.grid_id),"region_name":r.region_name,"observation_date":date.isoformat(),"index":index,"value":getattr(r,index),"quality_pass":bool(r.quality_pass),"valid_fraction":r.valid_fraction} for r in d.itertuples()]
    n=len(cells); expected=int(region_meta["grid_cell_count"])
    return envelope({"region_name":region_meta["region_name"],"index":index,"index_interpretation":INDEXES[index],"observation_date":date.isoformat(),"coverage":{"expected_grid_cells":expected,"available_grid_cells":n,"missing_grid_cells":expected-n,"coverage_pct":round(100*n/expected,4)},"cells":json_safe(cells)},{"grid_join_key":"grid_id","source":"accepted Sentinel-2 SR Harmonized observations"})

@router.get("/summary")
def vegetation_summary(region:str|None=None,store:DataStore=Depends(get_store)):
    df=store.history_frame("vegetation","acquisition")
    if region:
        name=store.normalize_region(region)["region_name"]
        df=df.loc[df.region_name==name]
    return envelope(json_safe(df.to_dict("records")),{"count":len(df),"frequency":"acquisition","source":"prepared historical vegetation acquisition summary"})
