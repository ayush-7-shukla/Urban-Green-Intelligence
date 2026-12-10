import pandas as pd

from datetime import timedelta, timezone

from src.feature_engineering import (_epoch_column, _latest_as_of, build_forecasting_candidates,
                                     build_historical_monitoring)
from src.quality_control import validate_forecast_target_alignment
from src.weather import FORECAST_VARIABLES, OpenMeteoClient
import pytest


def test_epoch_parser_accepts_milliseconds_and_seconds():
    result = _epoch_column(pd.Series([1743465600000, 1743465600]))
    assert result.iloc[0] == result.iloc[1]
    assert result.iloc[0] == pd.Timestamp("2025-04-01T00:00:00Z")


def test_latest_as_of_rejects_product_unavailable_at_issue():
    frame = pd.DataFrame({
        "_acquisition": pd.to_datetime(["2025-03-20", "2025-03-25"], utc=True),
        "_available": pd.to_datetime(["2025-03-22", "2025-04-02"], utc=True),
        "value": [1, 2],
    })
    selected = _latest_as_of(frame, pd.Timestamp("2025-04-01T00:00:00Z"), 45)
    assert selected["value"] == 1


def test_historical_monitoring_skips_s2_acquired_before_but_available_after_target():
    landsat = pd.DataFrame({
        "grid_id": ["g1"], "region_id": [1], "region_name": ["FRI"],
        "latitude": [30.0], "longitude": [78.0], "observation_date": ["2025-04-02"],
        "acquisition_time_utc": [1743571080000], "LST_Celsius": [35.0],
    })
    sentinel = pd.DataFrame({
        "grid_id": ["g1", "g1"], "latest_acquisition_ms": [1743484680000, 1743484680000],
        "latest_generation_ms": [1743500000000, 1743390000000],
        "NDVI": [0.9, 0.4], "NDBI": [0.2, -0.1], "NDWI": [-0.3, -0.4],
    })
    elevation = pd.DataFrame({"grid_id": ["g1"], "elevation_m": [500.0], "valid_fraction": [1.0]})
    result = build_historical_monitoring(landsat, sentinel, elevation)
    assert result.loc[0, "NDVI"] == 0.4
    assert result.loc[0, "sentinel_available_at"] <= result.loc[0, "target_time"]


def test_forecast_hourly_alignment_allows_preceding_hour_but_rejects_future():
    aligned = pd.DataFrame({
        "target_time": ["2025-04-03T05:18:00Z"],
        "weather_forecast_valid_time": ["2025-04-03T05:00:00Z"],
    })
    validate_forecast_target_alignment(aligned)
    future = aligned.copy()
    future["weather_forecast_valid_time"] = "2025-04-03T06:00:00Z"
    with pytest.raises(ValueError, match="preceding hourly"):
        validate_forecast_target_alignment(future)
    too_old = aligned.copy()
    too_old["weather_forecast_valid_time"] = "2025-04-03T04:00:00Z"
    with pytest.raises(ValueError, match="within tolerance"):
        validate_forecast_target_alignment(too_old)


class _ForecastStub:
    def __init__(self):
        self.fetches = 0

    @staticmethod
    def select_available_run(issue_time, availability_lag_hours=6):
        return OpenMeteoClient.select_available_run(issue_time, availability_lag_hours)

    def fetch_forecast_run(self, latitude, longitude, run_time, target_time):
        self.fetches += 1
        run_time = run_time.astimezone(timezone.utc)
        target_time = target_time.astimezone(timezone.utc)
        return {
            "temperature_2m": 20.0, "shortwave_radiation": 100.0,
            "precipitation": 0.0, "cloud_cover": 20.0,
            "forecast_initialization_time": run_time.isoformat().replace("+00:00", "Z"),
            "weather_forecast_valid_time": target_time.isoformat().replace("+00:00", "Z"),
            "weather_forecast_lead_hours": (target_time-run_time).total_seconds()/3600,
            "weather_forecast_available_at": (run_time+timedelta(hours=6)).isoformat().replace("+00:00", "Z"),
            "weather_model": "ecmwf_ifs", "weather_retrieved_at": "2026-12-10T00:00:00Z",
        }


def _forecast_inputs(target_time):
    epoch = lambda value: pd.Timestamp(value).value // 1_000_000
    targets = pd.DataFrame([{
        "grid_id": "g1", "region_id": 1, "region_name": "FRI", "latitude": 30.3, "longitude": 78.0,
        "observation_date": pd.Timestamp(target_time).date().isoformat(),
        "acquisition_time_utc": epoch(target_time), "LST_Celsius": 35.0,
        "valid_fraction": 1.0, "source_image_ids": "scene", "quality_pass": True,
    }])
    prior = pd.DataFrame([{
        "grid_id": "g1", "acquisition_time_utc": epoch("2024-02-01T12:00:00Z"),
        "product_generated_ms": epoch("2024-02-01T12:00:00Z"), "LST_Celsius": 30.0,
    }])
    sentinel = pd.DataFrame([{
        "grid_id": "g1", "latest_acquisition_ms": epoch("2024-03-10T12:00:00Z"),
        "latest_generation_ms": epoch("2024-03-10T12:00:00Z"),
        "NDVI": 0.4, "NDBI": -0.1, "NDWI": -0.2,
    }])
    elevation = pd.DataFrame({"grid_id": ["g1"], "elevation_m": [500.0]})
    weather = pd.DataFrame({"time": pd.date_range("2024-03-01", "2024-03-18", freq="h", tz="UTC")})
    weather["region_name"] = "FRI"
    weather["historical_available_at"] = weather["time"] + pd.Timedelta(hours=120)
    for name in FORECAST_VARIABLES:
        weather[name] = 0.0 if name != "temperature_2m" else 15.0
    return targets, prior, sentinel, elevation, weather


def test_forecast_keeps_36_day_previous_lst_with_mandatory_age_feature():
    inputs = _forecast_inputs("2024-03-17T12:00:00Z")
    client = _ForecastStub()
    result = build_forecasting_candidates(*inputs[:4], inputs[4], client=client)
    assert len(result) == 3
    assert result["quality_pass"].all()
    assert result["LST_age_days"].between(32, 60).all()
    assert result["LST_age_days"].notna().all()
    assert set(result["forecast_horizon_hours"]) == {24, 48, 72}


def test_forecast_omits_targets_before_archive_run_is_available():
    inputs = _forecast_inputs("2024-03-14T05:00:00Z")
    client = _ForecastStub()
    result = build_forecasting_candidates(*inputs[:4], inputs[4], client=client)
    assert result.empty
    assert client.fetches == 0


class _MissingRunStub(_ForecastStub):
    def fetch_forecast_run(self, latitude, longitude, run_time, target_time):
        raise ValueError("No forecast for run in archived endpoint")


def test_forecast_records_archived_run_gap_as_rejection_not_a_silent_model_swap():
    inputs = _forecast_inputs("2024-03-17T12:00:00Z")
    result = build_forecasting_candidates(*inputs[:4], inputs[4], client=_MissingRunStub())
    assert len(result) == 3
    assert not result["quality_pass"].any()
    assert result["rejection_reason"].str.contains("archived_forecast_run_unavailable").all()
    assert result["weather_model"].isna().all()
