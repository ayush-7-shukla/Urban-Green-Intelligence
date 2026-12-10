from __future__ import annotations
import hashlib
from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.responses import JSONResponse
from ..config import settings
from ..dependencies import get_store
from ..errors import APIError, unavailable
from ..store import DataStore

router=APIRouter(prefix="/geometry",tags=["Geometry"])


def _etag(store:DataStore,rel:str):
    if store.manifest:
        for a in store.manifest.get("artifacts",[]):
            if a.get("relative_path")==rel: return '"'+a["sha256"]+'"'
    p=store.path(rel)
    if not p.is_file(): raise unavailable("GEOMETRY_UNAVAILABLE","Authoritative geometry is unavailable.")
    return '"'+hashlib.sha256(p.read_bytes()).hexdigest()+'"'


def _response(fc,etag,if_none_match):
    headers={"ETag":etag,"Cache-Control":"public, max-age=86400, immutable"}
    if if_none_match and if_none_match.strip()==etag: return Response(status_code=304,headers=headers)
    return JSONResponse(content=fc,headers=headers)


@router.get("/regions",summary="Authoritative study-region GeoJSON",description="Returns the original six WGS84 study-region polygons.")
def study_regions(if_none_match:str|None=Header(default=None),store:DataStore=Depends(get_store)):
    return _response(store.geometry("regions"),_etag(store,"geometry/study_regions.geojson"),if_none_match)


@router.get("/grids",summary="Authoritative grid polygons",description="Returns full uncut cells; geometry is fetched separately from forecast values.")
def grids(region:str|None=Query(default=None,description="Allowlisted region name or slug."),
          if_none_match:str|None=Header(default=None),store:DataStore=Depends(get_store)):
    if region:
        item=store.normalize_region(region); slug=item["region_slug"]; rel=item["region_geojson"]
        fc=store.region_grid(slug)
    else:
        rel="geometry/grid_100m.geojson"; fc=store.geometry("grid")
    raw_size=store.path(rel).stat().st_size
    if raw_size>settings.max_geometry_response_bytes: raise APIError(413,"GEOMETRY_RESPONSE_TOO_LARGE","The geometry collection exceeds the configured local response limit.")
    return _response(fc,_etag(store,rel),if_none_match)


@router.get("/grids/{grid_id}",summary="One authoritative grid cell")
def grid_feature(grid_id:str,store:DataStore=Depends(get_store)):
    if len(grid_id)>64 or "/" in grid_id or "\\" in grid_id: raise APIError(404,"UNKNOWN_GRID","The requested grid ID is not in the verified catalog.")
    fc=store.geometry("grid")
    for feature in fc.get("features",[]):
        if feature.get("properties",{}).get("grid_id")==grid_id: return feature
    raise APIError(404,"UNKNOWN_GRID","The requested grid ID is not in the verified catalog.")
