# Final temporal leakage audit

Audit covers the accepted 60-day cohort with exact model input timestamps and documented estimated availability fields. All counts below are violations; zero is required.

- `sentinel_acquisition_after_issue`: 0
- `sentinel_estimated_availability_after_issue`: 0
- `previous_lst_acquisition_after_issue`: 0
- `previous_lst_estimated_availability_after_issue`: 0
- `weather_initialization_after_issue`: 0
- `weather_estimated_availability_after_issue`: 0
- `weather_valid_after_target`: 0
- `weather_valid_target_hour_mismatch_over_1h`: 0
- `forecast_horizon_mismatch`: 0
- `weather_lead_mismatch`: 0
- `rainfall_availability_after_issue`: 0
- `invalid_rainfall_window`: 0
- `negative_satellite_index_age`: 0
- `satellite_age_over_45_days`: 0
- `previous_lst_age_mismatch`: 0
- `target_in_predictor_allowlist`: 0

Target-label availability for chronological split boundaries uses Landsat `DATE_PRODUCT_GENERATED` plus the configured 24-hour conservative buffer, consistent with D008. This is estimated availability, not observed Earth Engine publication time. Target label generation mapping missing rows: 0. No records were silently dropped; any boundary purge is enumerated in `data/final/splits/UGI_Purged_Target_Dates.csv`.
