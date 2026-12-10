# Full historical collection status

**Status:** Full historical collection and integration complete, approved 2026-12-10. ML training remains stopped pending user approval.  
**Data window:** Satellite sources 2018-01-01 through latest catalog data in 2026; historical ERA5 2018-01-01 through 2026-12-04 inclusive, the latest complete day observed during the initial availability probe.

## Approved settings

- Six existing regions and 2,400 permanent 100 m grid cells in EPSG:32644.
- Sentinel-2 v4 and Landsat 8/9 source QA thresholds unchanged; minimum valid coverage 0.80.
- Previous-LST max age is 60 days, with mandatory `LST_age_days`; a parallel 32-day baseline is planned. The 90-day rule is not used.
- Historical weather is explicit ERA5 with estimated +120 h availability. Forecast weather is explicit ECMWF IFS Single Runs with estimated +6 h availability. Previous Runs is not a historical forecast substitute.
- No paid endpoint or service is enabled.

## Preflight

- Local disk free before start: 131.1 GB on E:.
- ERA5 latest-day probe at FRI: 240/240 hourly records complete through 2026-12-04; 144 hours for Dec 5–10 were null. The extraction end date is therefore set to Dec 5 exclusive.
- Current request pacing is one request per second per client, with hashed response caching. The expected historical weather volume is about 648 location-month requests before reusing pilot chunks; this is below the published free-tier daily request limit when run as configured.
- Full satellite batches use the existing SQLite checkpoints, SHA-256 verification, bounded retries and task monitoring. Verified Jan–Jun 2025 pilot exports and SRTM elevation are reused.

## Completed weather source

Historical ERA5 is now collected and validated: **469,440 location-hour rows** (78,240 unique hourly timestamps at each of six configured region coordinates), 2018-01-01 through 2026-12-04 inclusive. All four variables have zero missing values and pass the configured unit/range validation. There are zero duplicate region-hour keys. The pilot rows contributed 15,264 reused hourly records. The weather source is one explicit model, `era5`, and retains region request coordinates, returned model-grid coordinates, exact valid time, estimated +120-hour availability, and attribution. All six configured coordinates resolve to the same model grid point (30.25°N, 78.00°E), so they are repeated regional context labels rather than independent weather measurements. Outputs are [Parquet](../data/processed/weather/historical_era5_2018_2026.parquet) and [CSV](../data/processed/weather/historical_era5_2018_2026.csv).

The run wrote 648 resumable region-month artifacts over 13.1 minutes between the first and last chunk writes. The upper bound without API response-cache hits was 630 historical requests (the April–June pilot-covered months were reused; March 2025 only needed its uncovered part). If each month-long, four-variable query is counted as three calls, that is at most 1,890 call equivalents total (average 144/min over the 13.1-minute span), below the published 10,000/day, 5,000/hour and 600/minute limits. All calls used the configured one-second pacing; no paid endpoint was used. See [Open-Meteo pricing and API limits](https://open-meteo.com/en/pricing) and [Single Runs documentation](https://open-meteo.com/en/docs/single-runs-api).

## Live checkpoints

Live counts are maintained in `reports/full_satellite_collection_status.json`, `reports/historical_weather_collection_status.json`, `checkpoints/exports.sqlite`, and the console run status. Satellite and forecast totals are not reported as final until all planned batches and local files validate. See `PROGRESS.md` for the most recent milestone.

## Final results

Satellite totals: `{"sentinel2": {"raw_rows": 1528800, "accepted_rows": 955323, "rejected_rows": 573477, "unique_acquisition_dates_sum_yearly": 637, "duplicate_key_rows": 0, "first_acquisition_date": "2018-01-15", "last_acquisition_date": "2026-12-09"}, "landsat": {"raw_rows": 700800, "accepted_rows": 197463, "rejected_rows": 503337, "unique_acquisition_dates_sum_yearly": 292, "duplicate_key_rows": 0, "first_acquisition_date": "2018-01-03", "last_acquisition_date": "2026-12-03"}}`.

Forecast totals by horizon: `[{"forecast_horizon_hours": 24, "candidate_rows": 72056, "accepted_rows": 50644, "candidate_target_times": 45, "regions": 6, "independent_target_times": 35, "accepted_regions": 6}, {"forecast_horizon_hours": 48, "candidate_rows": 69966, "accepted_rows": 48532, "candidate_target_times": 44, "regions": 6, "independent_target_times": 33, "accepted_regions": 6}, {"forecast_horizon_hours": 72, "candidate_rows": 69966, "accepted_rows": 48530, "candidate_target_times": 44, "regions": 6, "independent_target_times": 33, "accepted_regions": 6}]`.

Forecast cohorts: `{"clean_60day_rows": 147706, "clean_32day_rows": 130509, "fallback_candidates_without_previous_LST": 35178}`.

Normalized forecast archive rows: 66,600; API cache misses: 609.

Earliest retained targets: `{"24": "2024-03-16 05:18:36.719+00:00", "48": "2024-04-09 05:18:02.862+00:00", "72": "2024-04-09 05:18:02.862+00:00"}`.

Verified ERA5 rows: 469,440; variables with no missing values: `{'temperature_2m': 0, 'shortwave_radiation': 0, 'precipitation': 0, 'cloud_cover': 0}`.

Satellite monthly/year/season/region detail: `full_satellite_quality_year_month_region.csv`; forecast coverage: `forecasting_year_month_season_region_horizon.csv`.

Satellite verified-batch time span: `{"first_verified_batch_at_utc": "2026-12-10 02:19:45.714965+00:00", "last_verified_batch_at_utc": "2026-12-10 05:42:27.598270+00:00", "elapsed_between_first_and_last_verified_seconds": 12161.883305, "note": "Checkpoint completion span excludes setup and the first task's initial queue time; GEE queue time varies.", "historical_weather_chunk_span": {"first_chunk_written_at_utc": "2026-12-10 02:20:06.144523+00:00", "last_chunk_written_at_utc": "2026-12-10 02:33:10.088876+00:00", "elapsed_between_first_and_last_chunk_seconds": 783.9443538188934}}`. Batch failures/retries: `[{"dataset": "landsat_qa_audit", "batches": 108, "retries": 0, "failed": 0}, {"dataset": "sentinel2_v4", "batches": 108, "retries": 0, "failed": 0}]`.

Year-partitioned integration active seconds: 3449.0.

Raw/processed bytes at report time: `{"raw": {"files": 2738, "bytes": 685081786}, "processed": {"files": 138, "bytes": 1412547442}}`. Model training remains stopped pending user approval.
