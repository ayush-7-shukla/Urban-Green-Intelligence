import pandas as pd
import pytest

from src.quality_control import validate_forecast_leakage, validate_grid_metadata


def _grid():
    return pd.DataFrame({
        "grid_id": ["a", "b"], "region_id": ["r1", "r1"], "region_name": ["FRI", "FRI"],
        "latitude": [30.1, 30.2], "longitude": [78.1, 78.2], "easting": [400000, 400100],
        "northing": [3350000, 3350100], "grid_column": [1, 2], "grid_row": [1, 1],
        "cell_size_m": [100, 100], "cell_area_m2": [10000, 10000],
        "centre_inside": [True, True], "inside_fraction": [1.0, 0.85],
    })


def test_grid_metadata_accepts_required_unique_cells():
    validate_grid_metadata(_grid(), expected_regions={"FRI"})


def test_grid_metadata_rejects_duplicate_ids():
    grid = _grid()
    grid.loc[1, "grid_id"] = "a"
    with pytest.raises(ValueError, match="unique"):
        validate_grid_metadata(grid)


def test_leakage_validator_accepts_known_as_of_sources():
    row = pd.DataFrame({
        "forecast_issue_time": ["2025-04-02T00:00:00Z"],
        "target_time": ["2025-04-03T00:00:00Z"], "forecast_horizon_hours": [24],
        "satellite_available_at": ["2025-04-01T00:00:00Z"],
    })
    validate_forecast_leakage(row, ["satellite_available_at"])


def test_leakage_validator_rejects_future_source_availability():
    row = pd.DataFrame({
        "forecast_issue_time": ["2025-04-02T00:00:00Z"],
        "target_time": ["2025-04-03T00:00:00Z"], "forecast_horizon_hours": [24],
        "satellite_available_at": ["2025-04-02T00:01:00Z"],
    })
    with pytest.raises(ValueError, match="availability exceeds"):
        validate_forecast_leakage(row, ["satellite_available_at"])
