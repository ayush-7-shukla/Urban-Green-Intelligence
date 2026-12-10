# Final historical dataset quality report

**Status:** Complete; ML training has not started.

Satellite start: 2018-01-01; exclusive end: 2027-01-01.
Historical ERA5 exclusive end: 2026-12-05.

## Satellite totals

| Source | Actual data dates | Raw rows | Accepted | Rejected | Duplicate keys | Yearly sum of unique dates |
|---|---|---:|---:|---:|---:|---:|
| sentinel2 | 2018-01-15 to 2026-12-09 | 1,528,800 | 955,323 | 573,477 | 0 | 637 |
| landsat | 2018-01-03 to 2026-12-03 | 700,800 | 197,463 | 503,337 | 0 | 292 |

## Historical ERA5

Explicit `era5`; 469,440 hourly region rows, 6 regions, 2018-01-01T00:00:00+00:00 to 2026-12-05T00:00:00+00:00 (exclusive); missing by variable: `{'temperature_2m': 0, 'shortwave_radiation': 0, 'precipitation': 0, 'cloud_cover': 0}`.

## Historical monitoring observations

| Year | Accepted Landsat target rows | Independent acquisition times | Regions |
|---:|---:|---:|---:|
| 2018 | 17,491 | 11 | 6 |
| 2019 | 13,857 | 8 | 6 |
| 2020 | 11,971 | 6 | 6 |
| 2021 | 17,482 | 13 | 6 |
| 2022 | 29,553 | 19 | 6 |
| 2023 | 29,781 | 18 | 6 |
| 2024 | 28,387 | 18 | 6 |
| 2025 | 23,944 | 14 | 6 |
| 2026 | 24,997 | 17 | 6 |

## Forecast coverage by horizon

| Horizon | Candidate rows | Accepted | Independent accepted target times | Regions with accepted rows |
|---:|---:|---:|---:|---:|
| 24 h | 72,056 | 50,644 | 35 | 6 |
| 48 h | 69,966 | 48,532 | 33 | 6 |
| 72 h | 69,966 | 48,530 | 33 | 6 |

Earliest actual target in the retained forecast candidate table by horizon: 24h: 2024-03-16 05:18:36.719+00:00; 48h: 2024-04-09 05:18:02.862+00:00; 72h: 2024-04-09 05:18:02.862+00:00.
Approved 60-day clean rows: 147,706; reproducible 32-day subset: 130,509; fallback candidates without prior LST: 35,178.
Normalized archived ECMWF IFS weather: 66,600 region/run-hour rows; response-cache misses: 609. Raw JSON API responses remain cached under `data/raw/weather/cache/`.

Forecast candidates by year and horizon:

| Year | Horizon | Candidates | Accepted | Independent accepted times | Regions |
|---:|---:|---:|---:|---:|---:|
| 2024 | 24 h | 23,115 | 9,660 | 7 | 6 |
| 2024 | 48 h | 21,025 | 9,660 | 7 | 6 |
| 2024 | 72 h | 21,025 | 9,659 | 7 | 6 |
| 2025 | 24 h | 23,944 | 19,708 | 12 | 6 |
| 2025 | 48 h | 23,944 | 19,387 | 11 | 6 |
| 2025 | 72 h | 23,944 | 19,387 | 11 | 6 |
| 2026 | 24 h | 24,997 | 21,276 | 16 | 6 |
| 2026 | 48 h | 24,997 | 19,485 | 15 | 6 |
| 2026 | 72 h | 24,997 | 19,484 | 15 | 6 |

Rajpur accepted rows by horizon:

- 24 h: 1,431 accepted rows from 16 independent target times.
- 48 h: 1,414 accepted rows from 15 independent target times.
- 72 h: 1,414 accepted rows from 15 independent target times.

Forecast rejection reason incidences (reasons can co-occur on one row):

- `missing_or_stale_previous_LST`: 36,762.
- `archived_forecast_run_unavailable`: 29,063.
- `missing_forecast_air_temperature`: 29,063.
- `missing_forecast_cloud_cover`: 29,063.
- `missing_forecast_precipitation`: 29,063.
- `missing_forecast_solar_radiation`: 29,063.
- `missing_or_stale_sentinel_indices`: 59.

The 2024 missing weather-field rejections coincide with explicitly unavailable archived ECMWF IFS runs; no substitute model or run was used.

## Detailed quality, region and time coverage

- Satellite monthly/year/season/region counts and Landsat QA diagnostics: `full_satellite_quality_year_month_region.csv`.
- Missing-value counts: `full_satellite_missing_values.csv`.
- Forecast month/season/region/horizon coverage: `forecasting_year_month_season_region_horizon.csv`.
- Forecast rejection reasons: `forecasting_rejection_reasons_year.csv`.
- Forecast leakage: all saved per-year checks are zero; see JSON for every checked condition.
- Forecast accepted predictor missing counts: `{'previous_LST_Celsius': 0, 'LST_age_days': 0, 'NDVI': 0, 'NDBI': 0, 'NDWI': 0, 'previous_7day_rainfall': 0, 'elevation_m': 0, 'forecast_air_temperature': 0, 'forecast_solar_radiation': 0, 'forecast_precipitation': 0, 'forecast_cloud_cover': 0}`.
- The independent target date counts are distinct Landsat acquisition times; repeated grid cells and horizons are not counted as independent target dates.

## Processing and storage

Earth Engine batch status: `[{'dataset': 'landsat_qa_audit', 'status': 'verified', 'batches': 108}, {'dataset': 'sentinel2_v4', 'status': 'verified', 'batches': 108}]`; retry/failure totals: `[{'dataset': 'landsat_qa_audit', 'batches': 108, 'retries': 0, 'failed': 0}, {'dataset': 'sentinel2_v4', 'batches': 108, 'retries': 0, 'failed': 0}]`.
Satellite verified-batch completion span: `{'first_verified_batch_at_utc': '2026-12-10 02:19:45.714965+00:00', 'last_verified_batch_at_utc': '2026-12-10 05:42:27.598270+00:00', 'elapsed_between_first_and_last_verified_seconds': 12161.883305, 'note': "Checkpoint completion span excludes setup and the first task's initial queue time; GEE queue time varies.", 'historical_weather_chunk_span': {'first_chunk_written_at_utc': '2026-12-10 02:20:06.144523+00:00', 'last_chunk_written_at_utc': '2026-12-10 02:33:10.088876+00:00', 'elapsed_between_first_and_last_chunk_seconds': 783.9443538188934}}`.
Year-partitioned integration active time: 3449.0 seconds across 9 completed years.
Current disk use under raw: 685,081,786 bytes; processed: 1,412,547,442 bytes.

## Quality limitations

The Landsat diagnostic coverage columns estimate how many grid cells would cross the area threshold under alternative single-mask removals. They do not preserve per-pixel LST under the alternative masks, so alternate cell means or pixel-level QA cannot be reconstructed from these summaries alone. The approved operational thresholds remain unchanged.

Raw source collections, rejected records, source timestamps and QA metadata are retained in year partitions. Weather and satellite publication delays are estimated bounds, not measured publication timestamps.
