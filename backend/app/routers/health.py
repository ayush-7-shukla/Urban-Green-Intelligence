from __future__ import annotations
from datetime import timezone
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from ..config import settings
from ..dependencies import get_store
from ..store import DataStore
from ..errors import unavailable

router=APIRouter(tags=["Health"])


def health(request:Request):
    started=getattr(request.app.state,"started_at",None)
    uptime=max(0.0,__import__('time').monotonic()-getattr(request.app.state,"monotonic_start",__import__('time').monotonic()))
    return {"status":"alive","application":"Urban Green Intelligence","api_version":settings.api_version,
            "environment":"local_read_only_prototype","started_at_utc":started.astimezone(timezone.utc).isoformat() if started else None,
            "uptime_seconds":round(uptime,3)}


@router.get("/health",summary="API liveness",description="Confirms the process is serving; this does not imply data readiness.")
def api_health(request:Request): return health(request)


@router.get("/ready",summary="Application data readiness")
def ready(store:DataStore=Depends(get_store)):
    data=dict(store.startup_result)
    data["status"]="ready" if data.get("status")=="ready" else "not_ready"
    if data["status"]!="ready": raise unavailable("APPLICATION_NOT_READY","One or more verified application artifacts are unavailable.")
    return {"status":"success","data":data,"metadata":{"remote_services_used":False}}
