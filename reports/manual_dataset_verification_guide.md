# Manual dataset verification guide

## Open these files first

1. `data/final/samples/UGI_Sample_20_Rows_With_Metadata.csv` for readable examples.
2. `data/final/samples/UGI_Sample_100_Rows.csv` for a reproducible broader development sample.
3. `data/final/forecasting/UGI_ML_Ready_15_Features.csv` for the candidate training matrix (do not train until approval).
4. `data/final/forecasting/UGI_Forecasting_Master_60Day.csv` for complete timestamps and source metadata.

## How to read one row

A row is a grid-cell forecast candidate. `forecast_issue_time` is when inputs are assumed to be available; `target_acquisition_time` is the actual Landsat observation used as the label. `forecast_horizon_hours` is the intended 24, 48 or 72 hours between them. `target_LST_Celsius` is future observed surface temperature, not air temperature. `previous_LST_Celsius` is a separate older surface observation; its age is `LST_age_days`. Sentinel indices come from `sentinel_observation_time`; their age is issue minus that time.

Check that target acquisition occurs after issue by the horizon and that Sentinel/LST/weather availability timestamps do not exceed issue. Availability values are conservative estimates based on source product generation plus configured delay, not exact publication timestamps. Rainfall uses an older delayed ERA5 week ending five days before issue; it is not rainfall in the immediate preceding week.

Different horizons can share the same Landsat target because the same observation can be forecast from different issue times. Nearby 100 m cells often share weather values because Open-Meteo weather is delivered on a much coarser model grid, not at 100 m resolution. Therefore 147,706 rows represent grid/horizon records, not 147,706 independent weather events; there are only 35 distinct target acquisition times.

The future model predictor columns are explicitly listed in `data/final/metadata/UGI_Feature_Schema.csv` and encoded in the 13/15 feature allowlists. Metadata and `record_id` are excluded from predictor matrices. `target_LST_Celsius` is the target and must never enter predictors.
