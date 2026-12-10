from fastapi import APIRouter, Depends, Query
from datetime import datetime
from ..dependencies import get_store
from ..store import DataStore
from ..utils.serialization import envelope,json_safe
from ..errors import APIError
from ..services.forecast_service import validate_horizon
from ..utils.datetime_utils import parse_utc

router=APIRouter(prefix="/models",tags=["Model analytics"])

@router.get("")
def registry(store:DataStore=Depends(get_store)):
    return envelope(store.model_registry(),{"count":len(store.model_registry()),"source":"verified model registry"})

@router.get("/comparison")
def comparison(store:DataStore=Depends(get_store)):
    return store.read_json("comparison")

@router.get("/{model_id}/metrics")
def model_metrics(model_id:str,store:DataStore=Depends(get_store)):
    store.model(model_id)
    obj=store.read_json("comparison")
    rows=[r for r in obj.get("metrics",[]) if r.get("model_name")==model_id]
    if not rows: raise APIError(404,"MODEL_METRICS_NOT_FOUND","No saved validation metrics exist for the requested model.")
    return envelope(rows[0],{"cohort":obj.get("cohort"),"model_id":model_id})

@router.get("/phase-comparison")
def phase_comparison(store:DataStore=Depends(get_store)):
    return store.read_json("phase_comparison")

@router.get("/region-metrics")
def region_metrics(store:DataStore=Depends(get_store)):
    return store.read_json("region_metrics")

@router.get("/horizon-metrics")
def horizon_metrics(store:DataStore=Depends(get_store)):
    return store.read_json("horizon_metrics")

@router.get("/acquisition-metrics")
def acquisition_metrics(store:DataStore=Depends(get_store)):
    return store.read_json("acquisition_metrics")

@router.get("/temporal-cv")
def temporal_cv(store:DataStore=Depends(get_store)):
    return store.read_json("temporal_cv")

@router.get("/feature-importance")
def feature_importance(model_id:str|None=None,store:DataStore=Depends(get_store)):
    data=store.read_json("features")
    if not model_id: return data
    store.model(model_id)
    if isinstance(data,dict) and isinstance(data.get("measures"),list):
        measures=[]
        for m in data["measures"]:
            vals=[x for x in m.get("values",[]) if x.get("model_name")==model_id]
            if vals: measures.append({**m,"values":vals})
        return envelope(measures,{"model_id":model_id,"importance_types":len(measures)})
    items=data.get("records",data.get("features",[])) if isinstance(data,dict) else data
    if isinstance(items,list):
        filtered=[x for x in items if x.get("model_id",x.get("model_name"))==model_id]
        return envelope(filtered,{"model_id":model_id,"count":len(filtered)})
    return data

@router.get("/hyperparameters")
def hyperparameters(store:DataStore=Depends(get_store)):
    data=store.read_json("train_validation_metrics")
    return data.get("hyperparameters",data)

@router.get("/predictions/sample")
def predictions_sample(limit:int=Query(100,ge=1,le=1000),region:str|None=None,model_id:str|None=None,
                       horizon_hours:int|None=Query(None),target_acquisition_time_utc:datetime|None=None,
                       grid_id:str|None=None,record_id:str|None=None,store:DataStore=Depends(get_store)):
    df=store.prediction_frame()
    if record_id:
        if len(record_id)>128 or "/" in record_id or "\\" in record_id: raise APIError(404,"RECORD_NOT_FOUND","The archived validation record was not found.")
        df=df.loc[df.record_id.astype(str)==record_id]
    if region: df=df.loc[df.region_name==store.normalize_region(region)["region_name"]]
    if model_id: store.model(model_id); df=df.loc[df.model_name==model_id]
    if horizon_hours is not None: validate_horizon(horizon_hours); df=df.loc[df.forecast_horizon_hours==horizon_hours]
    if target_acquisition_time_utc is not None:
        exact=parse_utc(target_acquisition_time_utc,"target_acquisition_time_utc")
        df=df.loc[df["__target_acquisition_time"]==exact]
    if grid_id:
        if len(grid_id)>64 or "/" in grid_id or "\\" in grid_id: raise APIError(404,"UNKNOWN_GRID","The requested grid ID is not in the verified catalog.")
        df=df.loc[df.grid_id.astype(str)==grid_id]
    cols=[x for x in ["record_id","grid_id","region_name","forecast_issue_time","target_acquisition_time","forecast_horizon_hours","model_name","predicted_LST_Celsius","actual_LST_Celsius","signed_error_Celsius"] if x in df]
    sample=df.sort_values("record_id").head(limit)[cols]
    return envelope(json_safe(sample.to_dict("records")),{"count":len(sample),"limit":limit,"partition":"validation","test_used":False,"filters":{"region":region,"model_id":model_id,"horizon_hours":horizon_hours,"target_acquisition_time_utc":exact.isoformat() if target_acquisition_time_utc is not None else None,"grid_id":grid_id,"record_id":record_id}})
