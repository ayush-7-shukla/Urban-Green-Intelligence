import pandas as pd
import pytest

from src.final_dataset_preparation import (
    FEATURES_13, FEATURES_15, TARGET, assign_year_split, derive_features,
    duplicate_forecasting_key_count, rainfall_window_is_valid,
    temporal_audit, quality_audit, validate_split_boundaries,
)


def sample_frame():
    return pd.DataFrame({
        "grid_id": ["g1", "g2"], "region_id": [1, 1], "region_name": ["FRI", "FRI"],
        "latitude": [30.3, 30.3], "longitude": [78.0, 78.0],
        "forecast_issue_time": ["2025-04-01T00:00:00Z"]*2,
        "target_time": ["2025-04-02T00:00:00Z"]*2,
        "target_satellite_acquisition_time": ["2025-04-02T00:00:00Z"]*2,
        "forecast_horizon_hours": [24, 24], "month": [4, 4],
        "target_source_image_ids": ["['img']"]*2, "target_valid_fraction": [1.0, 1.0],
        "target_LST_Celsius": [30.0, 31.0], "NDVI": [.4, .5], "NDBI": [-.1, -.2], "NDWI": [-.2, -.3],
        "sentinel_observation_time": ["2025-03-30T00:00:00Z"]*2,
        "sentinel_available_at": ["2025-03-31T00:00:00Z"]*2,
        "previous_7day_rainfall": [5.0, 6.0], "rainfall_window_start_time": ["2025-03-20T00:00:00Z"]*2,
        "rainfall_window_end_time": ["2025-03-27T00:00:00Z"]*2,
        "rainfall_data_available_at": ["2025-04-01T00:00:00Z"]*2, "elevation_m": [600., 610.],
        "forecast_air_temperature": [25., 26.], "forecast_solar_radiation": [500., 510.],
        "forecast_precipitation": [0., 1.], "forecast_cloud_cover": [10., 20.],
        "weather_model": ["ecmwf_ifs"]*2, "weather_forecast_initialization_time": ["2025-03-31T12:00:00Z"]*2,
        "weather_forecast_available_at": ["2025-03-31T18:00:00Z"]*2,
        "weather_forecast_valid_time": ["2025-04-01T23:00:00Z"]*2,
        "weather_forecast_lead_hours": [35., 35.],
        "previous_LST_Celsius": [29., 28.], "previous_LST_observation_time": ["2025-03-20T00:00:00Z"]*2,
        "previous_LST_available_at": ["2025-03-25T00:00:00Z"]*2, "LST_age_days": [12., 12.],
    })


def test_feature_allowlists_are_exact_and_target_excluded():
    assert len(FEATURES_13) == 13 and len(FEATURES_15) == 15
    assert set(FEATURES_13).issubset(FEATURES_15)
    assert TARGET not in FEATURES_13 + FEATURES_15


def test_derived_month_satellite_age_and_rain_alias():
    out = derive_features(sample_frame())
    assert out.month.tolist() == [4, 4]
    assert out.satellite_index_age_days.tolist() == pytest.approx([2.0, 2.0])
    assert out.lagged_7day_rainfall_mm.tolist() == [5.0, 6.0]
    assert out.target_issue_interval_hours.tolist() == [24.0, 24.0]


def test_rainfall_window_is_seven_days_and_available_as_of_issue():
    issue = pd.Series(["2025-04-01T00:00:00Z", "2025-04-01T00:00:00Z"])
    start = pd.Series(["2025-03-20T00:00:00Z", "2025-03-21T00:00:00Z"])
    end = pd.Series(["2025-03-27T00:00:00Z", "2025-03-28T00:00:00Z"])
    assert rainfall_window_is_valid(issue, start, end).tolist() == [True, False]


def test_forecasting_key_duplicate_detection_includes_horizon():
    df = sample_frame()
    assert duplicate_forecasting_key_count(df) == 0
    duplicate = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    assert duplicate_forecasting_key_count(duplicate) == 1
    duplicate.loc[2, "forecast_horizon_hours"] = 48
    assert duplicate_forecasting_key_count(duplicate) == 0


def test_year_split_uses_calendar_year():
    df = pd.DataFrame({"target_time": pd.to_datetime(["2024-03-01T00:00:00Z", "2025-03-01T00:00:00Z", "2026-03-01T00:00:00Z"], utc=True)})
    assert assign_year_split(df).tolist() == ["train_2024", "validation_2025", "test_2026"]


def test_validation_split_boundary_requires_label_availability_before_next_issue():
    rows=[]
    for split, date, issue, ready in [
        ("train", "2025-01-01", "2024-12-29", "2025-01-03"),
        ("validation", "2025-02-01", "2025-01-29", "2025-02-03"),
        ("test", "2025-03-01", "2025-02-26", "2025-03-03"),
    ]:
        rows.append({"temporal_split":split,"target_acquisition_time":pd.Timestamp(date,tz="UTC"),
                     "forecast_issue_time":pd.Timestamp(issue,tz="UTC"),"target_label_available_at_estimated":pd.Timestamp(ready,tz="UTC"),
                     "grid_id":"g","target_time":pd.Timestamp(date,tz="UTC"),"forecast_horizon_hours":72})
    good=pd.DataFrame(rows)
    assert validate_split_boundaries(good)["label_availability_respected"]
    bad=good.copy(); bad.loc[0,"target_label_available_at_estimated"] = pd.Timestamp("2025-01-30",tz="UTC")
    assert not validate_split_boundaries(bad)["label_availability_respected"]


def test_temporal_split_record_ids_are_stable():
    df=sample_frame()
    a=derive_features(df); b=derive_features(df.iloc[::-1].reset_index(drop=True))
    assert a.set_index("grid_id").record_id.to_dict()==b.set_index("grid_id").record_id.to_dict()


def test_missing_value_and_invalid_range_detection():
    df=derive_features(sample_frame())
    assert quality_audit(df)["missing_required_predictors_and_target"] == 0
    df.loc[0,"NDVI"] = None
    assert quality_audit(df)["missing_required_predictors_and_target"] == 1
    df.loc[0,"NDVI"] = 1.2
    assert quality_audit(df)["invalid_value_counts"]["ndvi_outside_minus1_1"] == 1


def test_temporal_leakage_check_detects_late_sentinel_availability():
    df=derive_features(sample_frame())
    clean=temporal_audit(df)
    assert sum(clean.values()) == 0
    df.loc[0,"sentinel_available_at"] = pd.Timestamp("2025-04-02T00:00:00Z")
    assert temporal_audit(df)["sentinel_estimated_availability_after_issue"] == 1


def test_exported_manifest_and_csv_parquet_verification():
    from src.final_dataset_preparation import verify_exports, ROOT
    manifest=ROOT/"data/final/DATASET_MANIFEST.json"
    if manifest.exists():
        result=verify_exports(manifest)
        assert result["status"] == "PASS"
        assert result["files_verified"] > 0

