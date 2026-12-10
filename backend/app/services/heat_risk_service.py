from __future__ import annotations

import math

import numpy as np
import pandas as pd

from ..errors import APIError
from ..store import DataStore, FORECAST_DISPLAY
from ..utils.datetime_utils import parse_utc
from src.heat_risk.classifier import CATEGORIES, thresholds_from_manifest


def validate_heat_horizon(value: int) -> None:
    if value not in (24, 48, 72):
        raise APIError(400, "UNSUPPORTED_HORIZON", "Forecast horizon must be 24, 48, or 72 hours.")


def _thresholds(store: DataStore):
    manifest = store.heat_risk_manifest()
    return manifest, thresholds_from_manifest(manifest)


def thresholds_response(store: DataStore) -> dict:
    manifest, thresholds = _thresholds(store)
    return {
        "methodology_version": manifest["methodology_version"],
        "reference_cutoff_utc": manifest["reference_cutoff_utc"],
        "reference_cutoff_source": manifest["reference_cutoff_source"],
        "season_timezone": manifest["season_timezone"],
        "season_definitions": manifest["season_definitions"],
        "percentiles": manifest["percentiles"],
        "weighting_method": manifest["weighting_method"],
        "weighted_quantile_convention": manifest["weighted_quantile_convention"],
        "support_minimums": manifest["support_minimums"],
        "seasons": [
            {**thresholds[season], "support": manifest["support"]["seasons"][season]}
            for season in ("DJF", "MAM", "JJA", "SON")
        ],
        "limitations": manifest["limitations"],
    }


def availability_response(store: DataStore, region=None, model=None, horizon=None):
    if region is not None:
        region_name = store.normalize_region(region)["region_name"]
    else:
        region_name = None
    if model is not None:
        store.model(model)
    if horizon is not None:
        validate_heat_horizon(horizon)
    frame = store.heat_risk_frame()
    groups = ["region_name", "model_name", "forecast_horizon_hours", "target_acquisition_time", "forecast_issue_time", "season", "classification_status"]
    rows = []
    for key, group in frame.groupby(groups, dropna=False, sort=True):
        r, m, h, target, issue, season, status = key
        if region_name and r != region_name: continue
        if model and m != model: continue
        if horizon is not None and int(h) != horizon: continue
        region_meta = store.normalize_region(str(r))
        available = int(group.grid_id.nunique())
        classified = int(group.predicted_category.isin(CATEGORIES).sum())
        expected = int(region_meta["grid_cell_count"])
        rows.append({
            "region_name": r, "region_id": region_meta["region_id"], "model_id": m,
            "model_display_name": FORECAST_DISPLAY.get(m, m), "forecast_horizon_hours": int(h),
            "forecast_issue_time_utc": pd.Timestamp(issue).isoformat(),
            "target_acquisition_time_utc": pd.Timestamp(target).isoformat(), "season": season,
            "threshold_status": status, "available_prediction_cells": available,
            "classified_cells": classified, "expected_grid_cells": expected,
            "classification_coverage_pct": round(100 * classified / expected, 4) if expected else 0.0,
        })
    return rows


def select_heat_risk(store: DataStore, region: str, model: str, horizon: int, target, issue=None):
    region_meta = store.normalize_region(region)
    model_meta = store.model(model)
    validate_heat_horizon(horizon)
    target_dt = pd.Timestamp(parse_utc(target, "target_acquisition_time_utc"))
    issue_dt = pd.Timestamp(parse_utc(issue, "forecast_issue_time_utc")) if issue is not None else None
    frame = store.heat_risk_frame()
    selected = frame.loc[
        frame.region_name.eq(region_meta["region_name"])
        & frame.model_name.eq(model_meta["model_id"])
        & pd.to_numeric(frame.forecast_horizon_hours).eq(horizon)
        & frame["__target_acquisition_time"].eq(target_dt)
    ]
    if issue_dt is not None:
        selected = selected.loc[selected["__forecast_issue_time"].eq(issue_dt)]
    if selected.empty:
        raise APIError(404, "HEAT_RISK_NOT_AVAILABLE", "No archived heat-risk classification is available for this selection.")
    if selected["__forecast_issue_time"].nunique() != 1:
        raise APIError(400, "AMBIGUOUS_FORECAST", "More than one archived issue matches; provide forecast_issue_time_utc.")
    if selected.grid_id.astype(str).duplicated().any():
        raise APIError(503, "HEAT_RISK_DATA_INVALID", "Heat-risk grid keys are not unique for this selection.")
    return region_meta, model_meta, selected.sort_values("grid_id").copy(), target_dt, selected["__forecast_issue_time"].iloc[0]


def _region_grid_ids(store: DataStore, region_meta: dict) -> list[str]:
    geometry = store.geometry("grid")
    expected = sorted({
        str(feature.get("properties", {}).get("grid_id"))
        for feature in geometry.get("features", [])
        if feature.get("properties", {}).get("region_name") == region_meta["region_name"]
    })
    if len(expected) != int(region_meta["grid_cell_count"]):
        raise APIError(503, "GEOMETRY_CATALOG_MISMATCH", "Authoritative region geometry does not match the verified grid catalog.")
    return expected


def _summary(region_meta: dict, model_meta: dict, rows: pd.DataFrame, expected_ids: list[str], target, issue):
    by_grid = {str(row.grid_id): row for row in rows.itertuples(index=False)}
    cells = []
    for grid_id in expected_ids:
        row = by_grid.get(grid_id)
        if row is None:
            cells.append({"grid_id": grid_id, "predicted_LST_Celsius": None, "predicted_category": "no_data",
                          "classification_status": "missing_prediction", "season": None,
                          "p50_celsius": None, "p90_celsius": None,
                          "observed_LST_Celsius_retrospective": None, "observed_category_retrospective": "no_data", "NDVI": None})
        else:
            cells.append({
                "grid_id": grid_id, "predicted_LST_Celsius": row.predicted_LST_Celsius,
                "predicted_category": row.predicted_category, "classification_status": row.classification_status,
                "season": row.season, "p50_celsius": row.p50_celsius, "p90_celsius": row.p90_celsius,
                "observed_LST_Celsius_retrospective": row.actual_LST_Celsius,
                "observed_category_retrospective": row.observed_category, "NDVI": row.NDVI if hasattr(row, "NDVI") else None,
                "prediction_error_predicted_minus_observed_celsius": float(row.predicted_LST_Celsius-row.actual_LST_Celsius) if pd.notna(row.predicted_LST_Celsius) and pd.notna(row.actual_LST_Celsius) else None,
            })
    pred_values = pd.to_numeric(pd.Series([cell["predicted_LST_Celsius"] for cell in cells]), errors="coerce")
    classified = [cell for cell in cells if cell["predicted_category"] in CATEGORIES]
    class_counts = {category: sum(cell["predicted_category"] == category for cell in cells) for category in CATEGORIES}
    total = len(expected_ids)
    available = int(rows.grid_id.nunique())
    classified_count = len(classified)
    percentages = {category: (100.0 * class_counts[category] / classified_count if classified_count else None) for category in CATEGORIES}
    statuses = {str(k): int(v) for k, v in rows.classification_status.value_counts().to_dict().items()}
    if total > available:
        statuses["missing_prediction"] = statuses.get("missing_prediction", 0) + total - available
    if "insufficient_historical_support" in statuses:
        threshold_status = "insufficient_historical_support"
    elif "invalid_threshold_calibration" in statuses:
        threshold_status = "invalid_threshold_calibration"
    else:
        threshold_status = "available"
    return {
        "application_mode": "Archived validation forecast demonstration",
        "region": region_meta["region_name"], "region_id": region_meta["region_id"],
        "model_id": model_meta["model_id"], "model_display_name": model_meta["display_name"],
        "forecast_horizon_hours": int(rows.forecast_horizon_hours.iloc[0]),
        "forecast_issue_time_utc": pd.Timestamp(issue).isoformat(),
        "target_acquisition_time_utc": pd.Timestamp(target).isoformat(),
        "season": str(rows.season.iloc[0]), "threshold_methodology_version": str(rows.threshold_methodology_version.iloc[0]),
        "threshold_status": threshold_status,
        "counts": {
            "total_assigned_grid_cells": total, "available_predicted_cells": available,
            "classified_cells": classified_count, "unclassified_cells": total-classified_count,
            "missing_prediction_cells": total-available,
            "low": class_counts["low"], "moderate": class_counts["moderate"], "high": class_counts["high"],
        },
        "category_percentages_among_classified_cells": percentages,
        "coverage": {
            "grid_coverage_pct": round(100 * available / total, 4) if total else 0.0,
            "classification_coverage_pct": round(100 * classified_count / total, 4) if total else 0.0,
            "denominator": "total assigned grid cells in this region; category percentages use classified cells only",
        },
        "classification_status_counts": statuses,
        "predicted_lst_summary_celsius": {
            "mean": float(pred_values.mean()) if pred_values.notna().any() else None,
            "minimum": float(pred_values.min()) if pred_values.notna().any() else None,
            "maximum": float(pred_values.max()) if pred_values.notna().any() else None,
        },
        "cells": cells,
        "cell_count_percentages_are_not_area_percentages": True,
        "actual_is_retrospective_evaluation_only": True,
    }


def map_response(store: DataStore, selection) -> dict:
    region_meta, model_meta, rows, target, issue = selection
    return _summary(region_meta, model_meta, rows, _region_grid_ids(store, region_meta), target, issue)


def summary_response(store: DataStore, selection) -> dict:
    result = map_response(store, selection)
    result.pop("cells", None)
    return result


def grid_response(store: DataStore, selection, grid_id: str) -> dict:
    region_meta, model_meta, rows, target, issue = selection
    if grid_id not in set(_region_grid_ids(store, region_meta)):
        raise APIError(404, "UNKNOWN_GRID", "The requested grid ID is not in the selected region's verified catalog.")
    match = rows.loc[rows.grid_id.astype(str).eq(grid_id)]
    if match.empty:
        raise APIError(404, "HEAT_RISK_NOT_AVAILABLE", "No archived heat-risk value is available for this grid and selection.")
    classified = match.iloc[0]
    forecasts = store.prediction_frame()
    source = forecasts.loc[forecasts.record_id.eq(classified.record_id) & forecasts.model_name.eq(model_meta["model_id"])]
    if len(source) != 1 or str(source.iloc[0].grid_id) != grid_id:
        raise APIError(503, "FORECAST_CLASSIFICATION_MISMATCH", "Classification and archived forecast record do not align.")
    source_row = source.iloc[0]
    feature_keys = ["NDVI", "NDBI", "NDWI", "elevation_m", "previous_LST_Celsius", "LST_age_days",
                    "satellite_index_age_days", "forecast_air_temperature", "forecast_solar_radiation",
                    "forecast_cloud_cover", "lagged_7day_rainfall_mm", "month", "forecast_horizon_hours"]
    feature_units = {"NDVI":"unitless index", "NDBI":"unitless index", "NDWI":"unitless index", "elevation_m":"m",
      "previous_LST_Celsius":"°C", "LST_age_days":"days", "satellite_index_age_days":"days",
      "forecast_air_temperature":"°C", "forecast_solar_radiation":"W/m²", "forecast_cloud_cover":"%",
      "lagged_7day_rainfall_mm":"mm", "month":"calendar month", "forecast_horizon_hours":"hours"}
    features = {key: source_row.get(key) for key in feature_keys}
    return {
        "grid_id": grid_id, "region_name": region_meta["region_name"],
        "predicted_category": classified.predicted_category,
        "classification_status": classified.classification_status,
        "predicted_LST_Celsius": classified.predicted_LST_Celsius,
        "NDVI": classified.get("NDVI"), "target_acquisition_time_utc": pd.Timestamp(target).isoformat(),
        "technical_details": {
            "forecast_issue_time_utc": pd.Timestamp(issue).isoformat(),
            "forecast_horizon_hours": int(classified.forecast_horizon_hours),
            "model_id": model_meta["model_id"], "model_display_name": model_meta["display_name"],
            "season": classified.season, "p50_celsius": classified.p50_celsius,
            "p90_celsius": classified.p90_celsius,
            "threshold_methodology_version": classified.threshold_methodology_version,
            "forecast_time_input_features": features, "feature_units": feature_units,
            "observed_LST_Celsius_retrospective": classified.actual_LST_Celsius,
            "observed_category_retrospective": classified.observed_category,
            "prediction_error_predicted_minus_observed_celsius": float(classified.predicted_LST_Celsius-classified.actual_LST_Celsius) if pd.notna(classified.predicted_LST_Celsius) and pd.notna(classified.actual_LST_Celsius) else None,
            "actual_is_retrospective_evaluation_only": True,
        },
    }


def metrics_response(store: DataStore, scope="overall", model=None, region=None, horizon=None, target=None, limit=100, offset=0):
    if model is not None: store.model(model)
    region_name = store.normalize_region(region)["region_name"] if region is not None else None
    if horizon is not None: validate_heat_horizon(horizon)
    target_dt = pd.Timestamp(parse_utc(target, "target_acquisition_time_utc")) if target is not None else None
    allowed = {"overall", "horizon", "region", "acquisition", "acquisition_balanced"}
    if scope not in allowed: raise APIError(400, "INVALID_METRIC_SCOPE", "Metric scope is not supported.")
    frame = store.heat_risk_metrics(scope)
    if model is not None and "model_name" in frame: frame=frame.loc[frame.model_name.eq(model)]
    if region_name is not None and "region_name" in frame: frame=frame.loc[frame.region_name.eq(region_name)]
    if horizon is not None and "forecast_horizon_hours" in frame: frame=frame.loc[pd.to_numeric(frame.forecast_horizon_hours).eq(horizon)]
    if target_dt is not None and "target_acquisition_time_utc" in frame:
        frame=frame.loc[pd.to_datetime(frame.target_acquisition_time_utc,utc=True).eq(target_dt)]
    records = frame.iloc[offset:offset+limit].replace({np.nan: None}).to_dict(orient="records")
    return {"scope":scope,"count":len(records),"total_matching_rows":len(frame),"offset":offset,"limit":limit,"metrics":records,
            "validation_acquisitions_are_not_independent_grid_horizon_rows":True}


def confusion_response(store: DataStore, scope="overall", model=None, region=None, horizon=None, target=None):
    scopes={"overall":"overall","horizon":"horizon","region":"region","target_acquisition":"target_acquisition"}
    if scope not in scopes: raise APIError(400,"INVALID_CONFUSION_SCOPE","Confusion-matrix scope is invalid.")
    if model is not None: store.model(model)
    region_name=store.normalize_region(region)["region_name"] if region is not None else None
    if horizon is not None: validate_heat_horizon(horizon)
    target_dt=pd.Timestamp(parse_utc(target,"target_acquisition_time_utc")) if target is not None else None
    frame=store.heat_risk_confusion()
    frame=frame.loc[frame.scope.eq(scopes[scope])]
    if model is not None: frame=frame.loc[frame.model_name.eq(model)]
    if region_name is not None and "region_name" in frame: frame=frame.loc[frame.region_name.eq(region_name)]
    if horizon is not None and "forecast_horizon_hours" in frame: frame=frame.loc[pd.to_numeric(frame.forecast_horizon_hours).eq(horizon)]
    if target_dt is not None and "target_acquisition_time_utc" in frame:
        frame=frame.loc[pd.to_datetime(frame.target_acquisition_time_utc,utc=True).eq(target_dt)]
    records=frame.replace({np.nan:None}).to_dict(orient="records")
    return {"scope":scope,"count":len(records),"confusion_matrix_cells":records,"categories":list(CATEGORIES),"test_data_included":False}
