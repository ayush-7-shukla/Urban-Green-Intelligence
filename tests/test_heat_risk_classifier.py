from __future__ import annotations

import numpy as np
import pandas as pd

from src.heat_risk.classifier import classify_series, classify_value, season_from_acquisition


THRESHOLDS = {
    "DJF": {"threshold_status": "supported", "p50_celsius": 10.0, "p90_celsius": 20.0},
    "MAM": {"threshold_status": "supported", "p50_celsius": 30.0, "p90_celsius": 40.0},
    "JJA": {"threshold_status": "insufficient_historical_support", "p50_celsius": None, "p90_celsius": None},
    "SON": {"threshold_status": "supported", "p50_celsius": 15.0, "p90_celsius": 25.0},
}


def test_threshold_boundaries_and_full_precision():
    assert classify_value(9.999999, "DJF", THRESHOLDS) == "low"
    assert classify_value(10.0, "DJF", THRESHOLDS) == "moderate"
    assert classify_value(19.999999, "DJF", THRESHOLDS) == "moderate"
    assert classify_value(20.0, "DJF", THRESHOLDS) == "high"
    assert classify_value(20.000001, "DJF", THRESHOLDS) == "high"


def test_missing_nonfinite_invalid_and_unsupported_values_return_no_data():
    for value in (None, np.nan, np.inf, -np.inf, "bad"):
        assert classify_value(value, "DJF", THRESHOLDS) == "no_data"
    assert classify_value(35.0, "JJA", THRESHOLDS) == "no_data"
    invalid = {"DJF": {"threshold_status": "supported", "p50_celsius": 20, "p90_celsius": 20}}
    assert classify_value(21, "DJF", invalid) == "no_data"
    assert classify_value(21, "bad-season", THRESHOLDS) == "no_data"


def test_season_uses_acquisition_month_in_asia_kolkata():
    # 2025-05-31 19:00 UTC is June 1 in India, so target season is JJA.
    assert season_from_acquisition("2025-05-31T19:00:00Z") == "JJA"
    assert season_from_acquisition("2025-12-31T20:00:00Z") == "DJF"
    assert season_from_acquisition(None) is None


def test_vectorized_classification_matches_scalar_and_preserves_index():
    values = pd.Series([9.0, 10.0, 20.0, 30.0, 35.0, np.nan], index=list("abcdef"))
    seasons = pd.Series(["DJF", "DJF", "DJF", "MAM", "JJA", "SON"], index=values.index)
    result = classify_series(values, seasons, THRESHOLDS)
    assert result.index.tolist() == values.index.tolist()
    assert result.tolist() == ["low", "moderate", "high", "moderate", "no_data", "no_data"]
