# ML readiness review

**Recommendation:** Do not train yet. Training is not started and requires approval after this review.

Usable forecast target acquisition times: 35.

## Accepted forecasts per year and horizon

| Year | Horizon | Accepted grid rows | Independent accepted target times | Accepted regions |
|---:|---:|---:|---:|---:|
| 2024 | 24 h | 9,660 | 7 | 6 |
| 2024 | 48 h | 9,660 | 7 | 6 |
| 2024 | 72 h | 9,659 | 7 | 6 |
| 2025 | 24 h | 19,708 | 12 | 6 |
| 2025 | 48 h | 19,387 | 11 | 6 |
| 2025 | 72 h | 19,387 | 11 | 6 |
| 2026 | 24 h | 21,276 | 16 | 6 |
| 2026 | 48 h | 19,485 | 15 | 6 |
| 2026 | 72 h | 19,484 | 15 | 6 |

## Seasonal and regional coverage

Target dates by season: `{'autumn': 12, 'spring': 10, 'summer': 1, 'winter': 12}`.
Rajpur accepted coverage by horizon: `[{'horizon': 24, 'region': 'Rajpur', 'candidate_rows': 3369, 'accepted_rows': 1431, 'independent_target_times': 16, 'distinct_grid_ids': 400}, {'horizon': 48, 'region': 'Rajpur', 'candidate_rows': 3279, 'accepted_rows': 1414, 'independent_target_times': 15, 'distinct_grid_ids': 400}, {'horizon': 72, 'region': 'Rajpur', 'candidate_rows': 3279, 'accepted_rows': 1414, 'independent_target_times': 15, 'distinct_grid_ids': 400}]`.
All six regions and each horizon are broken down in `final_dataset_quality_report.md` and the linked CSV detail tables.

## Data completeness

Missing required predictors in clean records: `{'previous_LST_Celsius': 0, 'LST_age_days': 0, 'NDVI': 0, 'NDBI': 0, 'NDWI': 0, 'previous_7day_rainfall': 0, 'elevation_m': 0, 'forecast_air_temperature': 0, 'forecast_solar_radiation': 0, 'forecast_precipitation': 0, 'forecast_cloud_cover': 0}`.
Clean 60-day rows: 147,706; 32-day comparison rows: 130,509; fallback candidates: 35,178.
The feature `LST_age_days` is mandatory in the 60-day dataset. The 32-day subset is available for sensitivity comparison. A separate fallback candidate table contains only records with valid targets and remaining predictors when previous LST is unavailable; no future-observation imputation is applied.

## Split feasibility

Calendar-year 2024/2025/2026 split structurally supported: **True**.
| Year | Min accepted target dates across horizons | Horizons | Min accepted regions | Seasons |
|---:|---:|---|---:|---|
| 2024 | 7 | [24, 48, 72] | 6 | ['autumn', 'winter'] |
| 2025 | 11 | [24, 48, 72] | 6 | ['autumn', 'spring', 'winter'] |
| 2026 | 15 | [24, 48, 72] | 6 | ['autumn', 'spring', 'summer', 'winter'] |

Chronological split grouped by target timestamp (all cells and horizons stay together):
| Split | Accepted rows | Target dates | Regions | Horizons | Seasons |
|---|---:|---:|---|---|---|
| train | 94,829 | 21 | ['Clement Town', 'Clock Tower', 'FRI', 'ISBT', 'Rajpur', 'Rispana'] | [24, 48, 72] | ['autumn', 'spring', 'winter'] |
| validation | 20,078 | 7 | ['Clement Town', 'Clock Tower', 'FRI', 'ISBT', 'Rajpur', 'Rispana'] | [24, 48, 72] | ['spring', 'winter'] |
| test | 32,799 | 7 | ['Clement Town', 'Clock Tower', 'FRI', 'ISBT', 'Rajpur', 'Rispana'] | [24, 48, 72] | ['autumn', 'spring', 'summer'] |

Region-held-out evaluation coverage:
| Held-out region | Accepted rows | Target dates | Horizons |
|---|---:|---:|---|
| Clement Town | 32,504 | 29 | [24, 48, 72] |
| Clock Tower | 26,265 | 28 | [24, 48, 72] |
| FRI | 26,725 | 31 | [24, 48, 72] |
| ISBT | 31,090 | 28 | [24, 48, 72] |
| Rajpur | 4,259 | 16 | [24, 48, 72] |
| Rispana | 26,863 | 28 | [24, 48, 72] |

## Validation recommendation

A chronological calendar-year split is structurally supported by the observed accepted data: each available forecast year has accepted dates for all three horizons and all six regions. Use 2024 for training, 2025 for validation, and the latest 2026 observations for test only with a rolling-origin check; 2024 starts after archive eligibility and 2026 is year-to-date. Keep every region cell and horizon for a Landsat acquisition in the same split. Add a separate leave-one-region-out evaluation.
Keep all grid cells and all 24/48/72-hour horizons for a Landsat acquisition in the same temporal split. Do not randomly split grid rows; nearby cells and horizons share observations and weather context.

## Approved predictor and target columns

Predictors: `LST_age_days`, `previous_LST_Celsius`, `NDVI`, `NDBI`, `NDWI`, `previous_7day_rainfall`, `elevation_m`, `forecast_air_temperature`, `forecast_solar_radiation`, `forecast_precipitation`, `forecast_cloud_cover`, `forecast_horizon_hours`, `weather_forecast_lead_hours`.
Target: `target_LST_Celsius`. Keep actual target LST out of the predictor matrix.
