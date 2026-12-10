"""Deterministic backend-only relative surface heat category assignment."""
from __future__ import annotations

from collections.abc import Mapping
import math

import numpy as np
import pandas as pd

from src.heat_risk import METHODOLOGY_VERSION

CATEGORIES = ("low", "moderate", "high")


def season_from_acquisition(value) -> str | None:
    """Return the season for the acquisition month in Asia/Kolkata."""
    if value is None or pd.isna(value):
        return None
    timestamp = pd.to_datetime(value, utc=True, errors="coerce")
    if pd.isna(timestamp):
        return None
    month = int(timestamp.tz_convert("Asia/Kolkata").month)
    return {12: "DJF", 1: "DJF", 2: "DJF", 3: "MAM", 4: "MAM", 5: "MAM",
            6: "JJA", 7: "JJA", 8: "JJA", 9: "SON", 10: "SON", 11: "SON"}[month]


def _threshold_for(season: str | None, thresholds: Mapping[str, Mapping]) -> tuple[float, float] | None:
    if season is None or season not in thresholds:
        return None
    row = thresholds[season]
    if row.get("threshold_status") != "supported":
        return None
    try:
        p50, p90 = float(row["p50_celsius"]), float(row["p90_celsius"])
    except (KeyError, TypeError, ValueError):
        return None
    if not math.isfinite(p50) or not math.isfinite(p90) or p50 >= p90:
        return None
    return p50, p90


def classify_value(predicted_lst, season: str | None, thresholds: Mapping[str, Mapping]) -> str:
    """Classify full-precision LST; invalid or unsupported inputs return no_data."""
    if predicted_lst is None or pd.isna(predicted_lst):
        return "no_data"
    try:
        value = float(predicted_lst)
    except (TypeError, ValueError):
        return "no_data"
    if not math.isfinite(value):
        return "no_data"
    bounds = _threshold_for(season, thresholds)
    if bounds is None:
        return "no_data"
    p50, p90 = bounds
    if value < p50:
        return "low"
    if value < p90:
        return "moderate"
    return "high"


def classify_series(values: pd.Series, seasons: pd.Series, thresholds: Mapping[str, Mapping]) -> pd.Series:
    """Vectorized deterministic classification preserving input index."""
    if len(values) != len(seasons):
        raise ValueError("values and seasons must have equal length")
    mapped = {season: _threshold_for(season, thresholds) for season in set(seasons.dropna().astype(str))}
    numbers = pd.to_numeric(values, errors="coerce").to_numpy(dtype=float, na_value=np.nan)
    labels = seasons.astype("object").to_numpy()
    result = np.full(len(values), "no_data", dtype=object)
    for season, bounds in mapped.items():
        if bounds is None:
            continue
        mask = (labels == season) & np.isfinite(numbers)
        p50, p90 = bounds
        result[mask & (numbers < p50)] = "low"
        result[mask & (numbers >= p50) & (numbers < p90)] = "moderate"
        result[mask & (numbers >= p90)] = "high"
    return pd.Series(result, index=values.index, name="category")


def thresholds_from_manifest(manifest: Mapping) -> dict[str, dict]:
    if manifest.get("methodology_version") != METHODOLOGY_VERSION:
        raise ValueError("Heat-risk methodology version does not match this backend")
    rows = manifest.get("thresholds")
    if not isinstance(rows, list):
        raise ValueError("Threshold manifest lacks threshold rows")
    result = {str(row.get("season")): row for row in rows}
    if len(result) != 4 or set(result) != {"DJF", "MAM", "JJA", "SON"}:
        raise ValueError("Threshold manifest must define all four seasons")
    return result
