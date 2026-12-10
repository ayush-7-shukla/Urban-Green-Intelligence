from functools import lru_cache
from pathlib import Path
import hashlib,json,logging
import pandas as pd
from fastapi import APIRouter,Depends
from pydantic import BaseModel,Field
from starlette.concurrency import run_in_threadpool
from ..dependencies import get_store
from ..store import DataStore
from ..errors import APIError,unavailable
from ..utils.serialization import envelope

log=logging.getLogger(__name__)
router=APIRouter(prefix="/inference",tags=["Archived inference"])
TRAINED={"linear_regression","ridge_regression","random_forest","xgboost"}
class InferenceRequest(BaseModel):
    record_id:str=Field(min_length=1,max_length=128)
    model_id:str

@lru_cache(maxsize=2)
def _load_model(path:str,model_id:str):
    import joblib
    from xgboost import XGBRegressor
    p=Path(path)
    if p.suffix==".json":
        model=XGBRegressor(); model.load_model(str(p)); return model
    return joblib.load(p)

def _manifest(store):
    path=store.config.model_root/"model_manifest.json"
    if not path.is_file(): raise unavailable("INFERENCE_UNAVAILABLE","Trusted model manifest is unavailable.")
    try: return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc: raise unavailable("INFERENCE_UNAVAILABLE","Trusted model manifest is invalid.") from exc

@router.post("/archived")
async def archived_inference(body:InferenceRequest,store:DataStore=Depends(get_store)):
    if body.model_id not in TRAINED: raise APIError(400,"UNSUPPORTED_INFERENCE_MODEL","Only the four trained Phase 2 models support saved-model inference.")
    frame=store.prediction_frame()
    rows=frame.loc[(frame.record_id.astype(str)==body.record_id)&(frame.model_name==body.model_id)]
    if rows.empty: raise APIError(404,"RECORD_NOT_FOUND","The archived validation record was not found.")
    row=rows.iloc[0]
    cfg=_manifest(store).get("models",{}).get(body.model_id)
    if not cfg: raise unavailable("MODEL_ARTIFACT_UNAVAILABLE","The requested trained model is not registered in the trusted manifest.")
    rel=cfg.get("joblib_artifact_path") if body.model_id=="xgboost" else cfg.get("artifact_path")
    rel=rel or cfg.get("artifact_path")
    path=store.raw_path(rel)
    if not path.is_file(): raise unavailable("MODEL_ARTIFACT_UNAVAILABLE","The trusted model artifact is missing.")
    features=cfg.get("feature_names",[])
    if not features: raise unavailable("INFERENCE_FEATURES_UNAVAILABLE","Trusted model feature ordering is unavailable.")
    missing=[x for x in features if x not in row.index]
    if missing: raise unavailable("INFERENCE_FEATURES_UNAVAILABLE","Required archived predictor features are unavailable.")
    raw=pd.DataFrame([{f:row[f] for f in features}],columns=features)
    try:
        model=await run_in_threadpool(_load_model,str(path),body.model_id)
        from src.ml.feature_transformations import transform_features
        X=transform_features(raw,cfg.get("feature_configuration"))
        if list(X.columns)!=features: raise ValueError("Transformed feature order differs from trusted model manifest")
        pred=float((await run_in_threadpool(model.predict,X))[0])
    except Exception as exc:
        log.exception("Archived inference failed for model %s",body.model_id)
        raise unavailable("MODEL_LOAD_FAILED","Saved-model inference failed.") from exc
    stored=float(row.predicted_LST_Celsius); delta=pred-stored
    return envelope({"record_id":body.record_id,"model_id":body.model_id,"predicted_LST_Celsius":pred,"stored_archived_prediction_Celsius":stored,"difference_from_archived_Celsius":delta,"agreement_within_1e-5_Celsius":abs(delta)<=1e-5,"mode":"archived_validation_record_replay","actual_LST_Celsius_returned":False,"test_data_used":False},{"feature_count":len(features),"artifact_loaded_lazily":True})
