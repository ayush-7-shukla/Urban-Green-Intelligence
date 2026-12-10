from __future__ import annotations
from datetime import datetime
from fastapi import APIRouter, Depends, Query
import pandas as pd
from ..dependencies import get_store
from ..store import DataStore
from ..services.forecast_service import filter_availability,select_forecast,map_response,summary_response
from ..utils.serialization import envelope,json_safe
from ..errors import APIError

router=APIRouter(prefix="/forecasts",tags=["Forecasting"])


@router.get("/availability",summary="Observed archived forecast combinations")
def availability(region:str|None=None,model:str|None=None,horizon_hours:int|None=None,
                 target_acquisition_time_utc:datetime|None=None,store:DataStore=Depends(get_store)):
    rows=filter_availability(store,region,model,horizon_hours,target_acquisition_time_utc)
    return envelope(rows,{"count":len(rows),"source":"verified availability matrix","cartesian_product_generated":False})


def _selection(region,model,horizon_hours,target_acquisition_time_utc,forecast_issue_time_utc,store):
    return select_forecast(store,region,model,horizon_hours,target_acquisition_time_utc,forecast_issue_time_utc)


@router.get("/map",summary="Archived forecast map values",description="Returns values keyed by grid_id; retrieve static geometry separately. Actual LST is retrospective.")
def forecast_map(region:str,model:str,horizon_hours:int,target_acquisition_time_utc:datetime,
                 forecast_issue_time_utc:datetime|None=None,store:DataStore=Depends(get_store)):
    chosen=_selection(region,model,horizon_hours,target_acquisition_time_utc,forecast_issue_time_utc,store)
    return envelope(map_response(chosen),{"grid_join_key":"grid_id","geometry_included":False,"test_data_included":False})


@router.get("/summary",summary="Statistics for selected archived forecast")
def forecast_summary(region:str,model:str,horizon_hours:int,target_acquisition_time_utc:datetime,
                     forecast_issue_time_utc:datetime|None=None,store:DataStore=Depends(get_store)):
    chosen=_selection(region,model,horizon_hours,target_acquisition_time_utc,forecast_issue_time_utc,store)
    return envelope(summary_response(chosen),{"scope":"selected available cells","retrospective_actual_is_not_forecast_input":True})


@router.get("/grid/{grid_id}",summary="Archived forecast and input details for one grid cell")
def grid_forecast_detail(grid_id:str,region:str,model:str,horizon_hours:int,target_acquisition_time_utc:datetime,
                         forecast_issue_time_utc:datetime|None=None,store:DataStore=Depends(get_store)):
    if len(grid_id)>64 or "/" in grid_id or "\\" in grid_id: raise APIError(404,"UNKNOWN_GRID","The requested grid ID is not in the verified catalog.")
    cat=pd.read_parquet(store.path("geometry/grid_catalog.parquet"),columns=["grid_id","region_name","region_id","latitude","longitude","elevation_m","inside_fraction"])
    geom=cat.loc[cat.grid_id.eq(grid_id)]
    if geom.empty: raise APIError(404,"UNKNOWN_GRID","The requested grid ID is not in the verified catalog.")
    chosen=_selection(region,model,horizon_hours,target_acquisition_time_utc,forecast_issue_time_utc,store)
    rows=chosen[2].loc[chosen[2].grid_id.astype(str).eq(grid_id)]
    if rows.empty: raise APIError(404,"FORECAST_NOT_AVAILABLE","No archived prediction is available for this grid and selection.")
    r=rows.iloc[0]; g=geom.iloc[0]
    if str(r.region_name)!=g.region_name: raise APIError(503,"FORECAST_GEOMETRY_MISMATCH","Forecast and geometry region assignments differ.")
    features={"NDVI":"unitless index","NDBI":"unitless index","NDWI":"unitless index","elevation_m":"m",
      "previous_LST_Celsius":"°C","LST_age_days":"days","satellite_index_age_days":"days",
      "forecast_air_temperature":"°C","forecast_solar_radiation":"W/m²","forecast_cloud_cover":"%",
      "lagged_7day_rainfall_mm":"mm","month":"calendar month","forecast_horizon_hours":"hours"}
    forecast_features={k:(r[k] if k in r.index else None) for k in features}
    response={"grid_id":grid_id,"region_name":g.region_name,"region_id":int(g.region_id),"latitude":float(g.latitude),"longitude":float(g.longitude),
      "inside_fraction":float(g.inside_fraction),"model_id":model,"forecast_horizon_hours":horizon_hours,
      "forecast_issue_time_utc":pd.Timestamp(r.forecast_issue_time).isoformat(),"target_acquisition_time_utc":pd.Timestamp(r.target_acquisition_time).isoformat(),
      "predicted_LST_Celsius":r.predicted_LST_Celsius,"actual_LST_Celsius_retrospective":r.actual_LST_Celsius,
      "prediction_error_predicted_minus_actual_Celsius":r.signed_error_Celsius,"absolute_error_Celsius":r.absolute_error_Celsius,
      "forecast_time_input_features":forecast_features,"feature_units":features,"actual_is_retrospective_outcome":True,
      "observation_availability":{"previous_LST_observation_time":r.get("previous_LST_observation_time"),"previous_LST_available_at":r.get("previous_LST_available_at"),
       "sentinel_observation_time":r.get("sentinel_observation_time"),"sentinel_available_at":r.get("sentinel_available_at"),
       "weather_model":r.get("weather_model"),"weather_forecast_initialization_time":r.get("weather_forecast_initialization_time"),"weather_forecast_available_at":r.get("weather_forecast_available_at")}}
    return envelope(json_safe(response),{"prediction_error_convention":"predicted minus actual","actual_is_retrospective":True})
