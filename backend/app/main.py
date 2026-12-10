from __future__ import annotations
import logging, time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from fastapi import FastAPI, Request, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from .config import settings
from .store import DataStore
from .dependencies import get_store
from .utils.serialization import envelope
from .routers import health, project, geometry, forecasts, vegetation, historical, models, inference, heat_risk

logging.basicConfig(level=getattr(logging,settings.logging_level.upper(),logging.INFO),format="%(asctime)s %(levelname)s %(name)s %(message)s")
log=logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app:FastAPI):
    store=DataStore(settings)
    app.state.store=store
    app.state.started_at=datetime.now(timezone.utc)
    app.state.monotonic_start=time.monotonic()
    store.startup_check()
    log.info("UGI backend started; data readiness=%s",store.startup_result.get("status"))
    yield
    log.info("UGI backend stopped")


app=FastAPI(title="Urban Green Intelligence API",version=settings.api_version,
  description=("Read-only local API for verified archived validation forecasts, authoritative GeoJSON, "
    "accepted satellite observations, acquisition-balanced histories and saved Phase 2 inference. "
    "Land surface temperature is not air temperature or a validated human heat-health risk score. "
    "All forecast examples are archived validation demonstrations; the held-out test remains locked."),
  docs_url="/docs",redoc_url="/redoc",openapi_url="/openapi.json",lifespan=lifespan,
  openapi_tags=[{"name":n,"description":d} for n,d in [
    ("Health","Server liveness and offline data readiness."),("Project","Project overview and regions."),
    ("Geometry","Immutable authoritative WGS84 GeoJSON."),("Forecasting","Archived validation forecast selections."),
    ("Vegetation","Accepted Sentinel-2 indices."),("Historical analysis","Acquisition-balanced Landsat and vegetation summaries."),
    ("Model analytics","Saved validation metrics and diagnostics."),("Archived inference","CPU inference on approved archived validation features."),
    ("Heat Risk","Relative surface heat categories using frozen historical seasonal thresholds; not a validated health-risk prediction.")]])
app.add_middleware(CORSMiddleware,allow_origins=list(settings.allowed_origins),allow_credentials=False,
                   allow_methods=["GET","POST"],allow_headers=["Content-Type","If-None-Match"],expose_headers=["ETag","Cache-Control"])


@app.exception_handler(StarletteHTTPException)
async def http_error_handler(request:Request,exc:StarletteHTTPException):
    detail=exc.detail
    if isinstance(detail,dict) and "code" in detail:
        code,message=detail["code"],detail["message"]
    else:
        code={404:"NOT_FOUND",405:"METHOD_NOT_ALLOWED"}.get(exc.status_code,"REQUEST_ERROR")
        message=detail if isinstance(detail,str) else "The request could not be completed."
    return JSONResponse(status_code=exc.status_code,content={"status":"error","error":{"code":code,"message":message}})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request:Request,exc:RequestValidationError):
    errors=[{"field":".".join(str(x) for x in e["loc"][1:]),"message":e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422,content={"status":"error","error":{"code":"REQUEST_VALIDATION_ERROR","message":"One or more request parameters are invalid.","details":errors}})


@app.exception_handler(Exception)
async def internal_error_handler(request:Request,exc:Exception):
    log.exception("Unhandled API error for %s %s",request.method,request.url.path)
    return JSONResponse(status_code=500,content={"status":"error","error":{"code":"INTERNAL_ERROR","message":"The request could not be completed due to an internal error."}})


@app.get("/health",tags=["Health"],summary="Server liveness")
def root_health(request:Request): return health.health(request)

@app.get(settings.api_prefix+"/regions",tags=["Project"],summary="Available study regions")
def root_regions(store:DataStore=Depends(get_store)):
    return envelope(store.regions,{"count":len(store.regions),"coordinate_order":"WGS84 longitude, latitude","measurement_crs":"EPSG:32644"})

for router in [health.router,project.router,geometry.router,forecasts.router,vegetation.router,historical.router,models.router,inference.router,heat_risk.router]:
    app.include_router(router,prefix=settings.api_prefix)

