from fastapi import APIRouter, Depends, Query
import pandas as pd
from ..dependencies import get_store
from ..store import DataStore
from ..utils.serialization import envelope,json_safe
from ..errors import APIError

router=APIRouter(prefix="/historical",tags=["Historical analysis"])

def _get(dataset,frequency,region,start_year,end_year,store):
    df=store.history_frame(dataset,frequency)
    if region:
        name=store.normalize_region(region)["region_name"]
        if "region_name" in df: df=df.loc[df.region_name==name]
    year_col="year" if "year" in df else None
    if start_year is not None or end_year is not None:
        if start_year is not None and end_year is not None and start_year>end_year: raise APIError(400,"INVALID_DATE_RANGE","start_year must not exceed end_year.")
        if year_col: 
            if start_year is not None: df=df.loc[df.year>=start_year]
            if end_year is not None: df=df.loc[df.year<=end_year]
        else:
            col="observation_date" if "observation_date" in df else "acquisition_time_utc"
            y=pd.to_datetime(df[col],utc=True).dt.year
            if start_year is not None: df=df.loc[y>=start_year]
            if end_year is not None: df=df.loc[y<=end_year]
    return df

@router.get("/lst")
def historical_lst(region:str|None=None,frequency:str=Query("acquisition",pattern="^(acquisition|monthly|yearly|seasonal)$"),start_year:int|None=None,end_year:int|None=None,store:DataStore=Depends(get_store)):
    df=_get("lst",frequency,region,start_year,end_year,store)
    return envelope(json_safe(df.to_dict("records")),{"count":len(df),"dataset":"historical Landsat LST","frequency":frequency,"temperature_unit":"°C","cutoff_exclusive_utc":"2026-05-25T00:00:00Z"})

@router.get("/vegetation")
def historical_vegetation(region:str|None=None,frequency:str=Query("acquisition",pattern="^(acquisition|monthly|yearly|seasonal)$"),start_year:int|None=None,end_year:int|None=None,store:DataStore=Depends(get_store)):
    df=_get("vegetation",frequency,region,start_year,end_year,store)
    return envelope(json_safe(df.to_dict("records")),{"count":len(df),"dataset":"accepted Sentinel-2 vegetation indices","frequency":frequency,"cutoff_exclusive_utc":"2026-05-25T00:00:00Z"})
