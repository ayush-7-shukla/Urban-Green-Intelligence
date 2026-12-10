"""Reusable spatial, temporal, index, temperature, and leakage checks."""
from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

GRID_REQUIRED = {
    "grid_id", "region_id", "region_name", "latitude", "longitude", "easting", "northing",
    "grid_column", "grid_row", "cell_size_m", "cell_area_m2", "centre_inside", "inside_fraction",
}


def validate_grid_metadata(frame: pd.DataFrame, expected_regions: Iterable[str] | None = None) -> None:
    missing = GRID_REQUIRED - set(frame.columns)
    if missing:
        raise ValueError(f"Grid metadata missing properties: {sorted(missing)}")
    if frame["grid_id"].isna().any() or frame["grid_id"].astype(str).duplicated().any():
        raise ValueError("Grid IDs must be non-null and unique")
    if expected_regions is not None:
        found = set(frame["region_name"].dropna().astype(str))
        if found != set(expected_regions):
            raise ValueError(f"Unexpected grid region assignments: {sorted(found)}")
    for column in ("latitude", "longitude", "easting", "northing", "cell_size_m", "cell_area_m2", "inside_fraction"):
        values = pd.to_numeric(frame[column], errors="coerce")
        if values.isna().any() or not np.isfinite(values).all():
            raise ValueError(f"{column} must contain finite values")
    if not frame["inside_fraction"].between(0, 1).all():
        raise ValueError("inside_fraction must be between 0 and 1")
    if frame["region_id"].isna().any() or frame["region_name"].isna().any():
        raise ValueError("Each grid cell must have a region assignment")
    if not pd.to_numeric(frame["cell_size_m"], errors="coerce").eq(100).all():
        raise ValueError("All permanent grid cells must report 100 m cell size")
    if not pd.to_numeric(frame["cell_area_m2"], errors="coerce").eq(10000).all():
        raise ValueError("All permanent grid cells must report 10,000 m² projected area")
    for column in ("grid_column", "grid_row"):
        if pd.to_numeric(frame[column], errors="coerce").isna().any():
            raise ValueError(f"{column} grid metadata must be present and numeric")
    if "centre_inside" in frame and not frame["centre_inside"].fillna(False).astype(bool).all():
        raise ValueError("Permanent grid contains a cell whose center is outside the study regions")
    if not frame["latitude"].between(-90, 90).all() or not frame["longitude"].between(-180, 180).all():
        raise ValueError("Invalid geographic coordinates")


def validate_satellite_frame(frame: pd.DataFrame, index_columns: list[str]) -> pd.DataFrame:
    result = frame.copy()
    for name in ("NDVI", "NDBI", "NDWI"):
        if name in result:
            values = pd.to_numeric(result[name], errors="coerce")
            result[f"{name}_range_ok"] = values.isna() | values.between(-1.000001, 1.000001)
    if "valid_fraction" in result:
        result["valid_fraction_ok"] = pd.to_numeric(result["valid_fraction"], errors="coerce").between(0, 1)
    if set(index_columns) <= set(result.columns) and result.duplicated(index_columns).any():
        raise ValueError(f"Conflicting/duplicate satellite key: {index_columns}")
    return result


def validate_forecast_leakage(frame: pd.DataFrame, availability_columns: Iterable[str]) -> None:
    issue = pd.to_datetime(frame["forecast_issue_time"], utc=True, errors="coerce")
    if issue.isna().any():
        raise ValueError("Invalid forecast_issue_time")
    for name in availability_columns:
        available = pd.to_datetime(frame[name], utc=True, errors="coerce")
        if (available.isna() | (available > issue)).any():
            raise ValueError(f"Feature availability exceeds issue time: {name}")
    target = pd.to_datetime(frame["target_time"], utc=True, errors="coerce")
    if target.isna().any() or (target <= issue).any():
        raise ValueError("target_time must be valid and later than issue time")
    hours = (target - issue).dt.total_seconds() / 3600
    if "forecast_horizon_hours" in frame and not np.allclose(hours, frame["forecast_horizon_hours"].astype(float)):
        raise ValueError("Target/issue timestamps disagree with forecast_horizon_hours")


def validate_forecast_target_alignment(frame: pd.DataFrame, tolerance_minutes: float = 60.0) -> None:
    """Require hourly forecast valid time to be the preceding hour, within one hour of target."""
    target = pd.to_datetime(frame["target_time"], utc=True, errors="coerce")
    valid = pd.to_datetime(frame["weather_forecast_valid_time"], utc=True, errors="coerce")
    if target.isna().any() or valid.isna().any():
        raise ValueError("Target or forecast valid time is missing/invalid")
    delta_minutes = (target - valid).dt.total_seconds() / 60
    if (delta_minutes < 0).any() or (delta_minutes >= tolerance_minutes).any():
        raise ValueError("Forecast valid time must be the preceding hourly value within tolerance")


def validate_weather_values(frame: pd.DataFrame) -> None:
    rules = {
        "temperature_2m": lambda values: np.isfinite(values),
        "shortwave_radiation": lambda values: np.isfinite(values) & (values >= 0),
        "precipitation": lambda values: np.isfinite(values) & (values >= 0),
        "cloud_cover": lambda values: np.isfinite(values) & values.between(0, 100),
    }
    for column, valid in rules.items():
        if column not in frame:
            raise ValueError(f"Weather table missing required variable {column}")
        values = pd.to_numeric(frame[column], errors="coerce")
        if values.isna().any() or not valid(values).all():
            raise ValueError(f"Weather variable failed presence/range checks: {column}")


def summarize_coverage(frame: pd.DataFrame, date_column: str, group_column: str = "region_name") -> pd.DataFrame:
    return frame.groupby([date_column, group_column], dropna=False).agg(
        rows=("grid_id", "size"), valid_rows=("quality_pass", "sum") if "quality_pass" in frame else ("grid_id", "count")
    ).reset_index()
