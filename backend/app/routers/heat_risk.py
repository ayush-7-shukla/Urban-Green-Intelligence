from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter, Depends, Query

from ..dependencies import get_store
from ..store import DataStore
from ..utils.serialization import envelope, json_safe
from ..services.heat_risk_service import (
    availability_response, confusion_response, grid_response, map_response,
    metrics_response, select_heat_risk, summary_response, thresholds_response,
)

router = APIRouter(prefix="/heat-risk", tags=["Heat Risk"])


@router.get("/thresholds", summary="Frozen historical seasonal thresholds")
def thresholds(store: DataStore = Depends(get_store)):
    data = thresholds_response(store)
    return envelope(data, {"thresholds_frozen_before_validation_classification": True})


@router.get("/availability", summary="Available archived heat-risk forecast combinations")
def availability(region: str | None = None, model: str | None = None,
                 horizon_hours: int | None = Query(default=None), store: DataStore = Depends(get_store)):
    rows = availability_response(store, region, model, horizon_hours)
    return envelope(rows, {"count": len(rows), "source": "frozen validation classifications", "cartesian_product_generated": False})


@router.get("/map", summary="Archived heat-risk categories by authoritative grid ID")
def heat_risk_map(region: str, model: str, horizon_hours: int = Query(ge=1, le=168),
                  target_acquisition_time_utc: datetime = Query(), forecast_issue_time_utc: datetime | None = Query(default=None),
                  store: DataStore = Depends(get_store)):
    selection = select_heat_risk(store, region, model, horizon_hours, target_acquisition_time_utc, forecast_issue_time_utc)
    data = map_response(store, selection)
    return envelope(data, {"grid_join_key": "grid_id", "geometry_included": False, "test_data_included": False,
                           "actual_fields_are_retrospective_only": True})


@router.get("/summary", summary="Reconciled counts and coverage for one heat-risk forecast")
def heat_risk_summary(region: str, model: str, horizon_hours: int = Query(ge=1, le=168),
                      target_acquisition_time_utc: datetime = Query(), forecast_issue_time_utc: datetime | None = Query(default=None),
                      store: DataStore = Depends(get_store)):
    selection = select_heat_risk(store, region, model, horizon_hours, target_acquisition_time_utc, forecast_issue_time_utc)
    return envelope(summary_response(store, selection), {"category_denominator": "classified cells", "coverage_denominator": "all assigned cells"})


@router.get("/grid/{grid_id}", summary="Heat-risk category for one forecast grid cell")
def grid_detail(grid_id: str, region: str, model: str, horizon_hours: int = Query(ge=1, le=168),
                target_acquisition_time_utc: datetime = Query(), forecast_issue_time_utc: datetime | None = Query(default=None),
                store: DataStore = Depends(get_store)):
    if len(grid_id) > 64 or "/" in grid_id or "\\" in grid_id:
        from ..errors import APIError
        raise APIError(404, "UNKNOWN_GRID", "The requested grid ID is not in the verified catalog.")
    selection = select_heat_risk(store, region, model, horizon_hours, target_acquisition_time_utc, forecast_issue_time_utc)
    return envelope(json_safe(grid_response(store, selection, grid_id)), {"actual_fields_are_retrospective_only": True})


@router.get("/metrics", summary="Archived validation heat-risk metrics")
def metrics(scope: str = "overall", model: str | None = None, region: str | None = None,
            horizon_hours: int | None = Query(default=None), target_acquisition_time_utc: datetime | None = Query(default=None),
            limit: int = Query(default=100, ge=1, le=200), offset: int = Query(default=0, ge=0),
            store: DataStore = Depends(get_store)):
    result = metrics_response(store, scope, model, region, horizon_hours, target_acquisition_time_utc, limit, offset)
    return envelope(json_safe(result), {"partition": "validation", "test_data_included": False})

@router.get("/confusion-matrix", summary="Archived validation heat-risk confusion-matrix counts")
def confusion_matrix(scope: str = "overall", model: str | None = None, region: str | None = None,
                     horizon_hours: int | None = Query(default=None), target_acquisition_time_utc: datetime | None = Query(default=None),
                     store: DataStore = Depends(get_store)):
    result = confusion_response(store, scope, model, region, horizon_hours, target_acquisition_time_utc)
    return envelope(json_safe(result), {"partition": "validation", "test_data_included": False})

