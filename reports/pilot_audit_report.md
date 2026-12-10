# Urban Green Intelligence — pilot audit and historical feasibility

**Audit date:** 2026-12-10  
**Scope:** 2025-04-01 through 2025-06-30 pilot and lookback data, plus catalog/API feasibility for 2018 through 2026-12-10.  
**Decision gate:** Pilot review only. No full historical collection or ML training was started.

## Executive findings

- Spatial assets remain consistent with the specified design: six regions, 2,400 unique 100 m cells, EPSG:32644, 400 cells per region, required IDs/coordinates/area/inside metadata, no duplicate IDs or polygon overlap.
- The verified `sentinel2_v4` collection has 96,000 rows over 40 dates. The 43,200-row lookback (18 dates, Jan–Mar) is separate from the 52,800-row pilot period (22 dates, Apr–Jun); it is used only for as-of features, never as a target. Coverage ≥0.80 retains 30,471 lookback and 36,317 pilot cell-date rows. There are no duplicate grid/date keys.
- Landsat has 48,000 raw cell-scene rows over 20 dates (10 Landsat 8, 10 Landsat 9), 400 raw rows per date and region. QA retains 14,413 rows across Jan–Jun, but only 3,984 target-period rows. The pilot has only three target acquisition dates, so this validates processing and timing rather than model generalization.
- The 6,045 forecast rejections are all `missing_or_stale_previous_LST`: 5,943 exceed the configured 32-day maximum age, and 102 have no preceding QA-approved observation in the collected Jan–Jun data (all Rajpur). There are no overlapping rejection reasons.
- A local 60-day previous-LST age cap would raise acceptance from 49.4% to 97.6%; 90 days raises it to 99.1%, but the incremental Rajpur inputs are 85–87 days old. The configured 32-day rule was not changed. This is a methodology choice for review.
- Leakage checks found zero violations in 11,952 forecast candidates, including availability-after-issue, target/issue interval, feature after target, or invalid hourly alignment. Historical S2 matching was corrected to enforce estimated availability by target; the integrated historical table has zero S2-after-target matches.
- Explicit ECMWF IFS Single Runs was available in all 34 monthly sample probes from 2024-03-14 through 2026-12-01; all four required forecast fields were present at all three leads. This is sampled feasibility, not an exhaustive archive audit. The official archive begins 2024-03-14, so exact-run forecast candidates cannot be built for 2018 through early 2024 with this source.

## 1. Spatial assets and metadata

The existing GEE assets were verified without modification. Six named study regions are present; each has 400 assigned grid cells. All 2,400 grid IDs are unique, the grid CRS is EPSG:32644, and the expected 100 m size, 10,000 m² area, region IDs/names, center coordinates, `inside_fraction`, and `centre_inside` metadata are populated. Region polygons have no detected overlap. See [spatial asset verification](spatial_asset_verification.json).

## 2. Satellite collections and QA

### Sentinel-2

| Partition | Dates | Raw rows | Coverage ≥0.80 | Duplicate grid/date keys |
|---|---:|---:|---:|---:|
| Pre-pilot lookback, Jan–Mar 2025 | 18 | 43,200 | 30,471 | 0 |
| Pilot, Apr–Jun 2025 | 22 | 52,800 | 36,317 | 0 |
| Total | 40 | 96,000 | 66,788 | 0 |

April 23 reference verification returned 2,400 unique cells; 2,399 pass coverage. Reference mean vs actual mean deltas are NDVI −0.009078, NDBI −0.000234, NDWI +0.015693, all within the existing ±0.10 comparison tolerance. The final production source is `sentinel2_v4`; earlier intermediate versions are excluded. Four historical monitoring rows had no S2 observation estimated available by target; the corrected as-of join retains 3,980 timely matches and has no post-target acquisitions or availability timestamps.

### Landsat raw and accepted counts

There are 20 distinct acquisition timestamps/dates, no duplicate grid/date/timestamp rows, and one scene per date. Sensor totals are Landsat 8: 10 scenes/24,000 cells; Landsat 9: 10 scenes/24,000 cells. Each date-region combination has 400 raw cells. Accepted counts below are QA-approved **satellite observations**, not forecast rejection counts. The detailed 120-row table has separate raw, unique, accepted, and QA-reason columns in [Landsat date-region QA CSV](pilot_audit_landsat_by_date_region.csv).

| Date (2025) | Sensor | Accepted per region in order: Clement Town, Clock Tower, FRI, ISBT, Rajpur, Rispana |
|---|---|---|
| Jan 06 | L8 | 0, 0, 0, 0, 0, 0 |
| Jan 14 | L9 | 400, 400, 400, 400, 240, 400 |
| Jan 22 | L8 | 0, 0, 0, 0, 0, 0 |
| Jan 30 | L9 | 400, 400, 400, 400, 264, 400 |
| Feb 07 | L8 | 0, 0, 0, 0, 0, 0 |
| Feb 23 | L8 | 400, 400, 371, 400, 0, 400 |
| Mar 03 | L9 | 400, 400, 365, 400, 0, 400 |
| Mar 11 | L8 | 0, 0, 0, 0, 0, 0 |
| Mar 19 | L9 | 400, 400, 379, 400, 10, 400 |
| Mar 27 | L8 | 0, 0, 0, 0, 0, 0 |
| Apr 04 | L9 | 400, 390, 379, 400, 0, 400 |
| Apr 12 | L8 | 0, 0, 0, 0, 0, 0 |
| Apr 20 | L9 | 0, 0, 0, 0, 0, 0 |
| Apr 28 | L8 | 0, 0, 0, 0, 95, 0 |
| May 06 | L9 | 0, 0, 0, 0, 0, 0 |
| May 14 | L8 | 400, 388, 332, 400, 0, 400 |
| May 22 | L9 | 0, 0, 0, 0, 0, 0 |
| May 30 | L8 | 0, 0, 0, 0, 0, 0 |
| Jun 07 | L9 | 0, 0, 0, 0, 0, 0 |
| Jun 23 | L9 | 0, 0, 0, 0, 0, 0 |

QA disposition for all 48,000 Landsat cell-scene rows: 14,413 pass the configured ≥0.80 valid area fraction; 33,587 fail that first-stage coverage gate; no further accepted row failed LST presence, uncertainty, or cloud-distance checks. The rejected total is 33,587 and the rejection class is exclusively `valid_fraction_below_threshold`.

The leave-one-mask-out counterfactual audit for these 33,587 rows found:

| Diagnostic reason for remaining below threshold | Rows |
|---|---:|
| Would reach ≥0.80 if both QA_PIXEL cloud screen and cloud-distance screen were omitted together | 93 |
| Would reach ≥0.80 if temperature uncertainty screen alone were omitted | 16,301 |
| No single-screen omission restores ≥0.80 coverage | 17,193 |

The groups are disjoint and total 33,587. Removing QA_PIXEL alone or cloud distance alone restores zero rows; removing terrain occlusion restores zero. These are counterfactual **area-coverage** results, not per-pixel QA bit counts. No threshold was changed. ST_B10 valid-area fractions were at least 0.96944, so missing thermal pixels did not explain the coverage rejects.

## 3. Forecast retention and rejection decomposition

| Horizon | Candidates | Accepted | Rejected | Accepted region counts: Clement, Clock Tower, FRI, ISBT, Rajpur, Rispana |
|---:|---:|---:|---:|---|
| 24 h | 3,984 | 1,969 | 2,015 | 400, 390, 379, 400, 0, 400 |
| 48 h | 3,984 | 1,969 | 2,015 | 400, 390, 379, 400, 0, 400 |
| 72 h | 3,984 | 1,969 | 2,015 | 400, 390, 379, 400, 0, 400 |

The same 2,015 rows fail at each horizon because each forecast candidate shares the same target and previous-LST lookup. Across all horizons the single rejection code is `missing_or_stale_previous_LST` (6,045 rows); there are no multi-reason overlaps. Source-level decomposition: 5,943 candidate-horizon rows have a previous QA-approved Landsat observation, but the latest is older than 32 days; 102 rows have no QA-approved previous observation in the collected source window. Those 102 are 34 target cells × three horizons, all Rajpur. Missing values in other predictors (S2 indices, rainfall, elevation, four forecast variables) account for zero rejections. Forecast weather model availability, invalid alignment, and other QA reasons account for zero.

Offline, source-bounded previous-LST age sweep:

| Maximum age | Accepted per horizon | All three horizons | Gain vs 32d | Coverage |
|---:|---:|---:|---:|---:|
| 30 days | 1,969 | 5,907 | 0 | 49.4% |
| 60 days | 3,889 | 11,667 | +5,760 | 97.6% |
| 90 days | 3,950 | 11,850 | +5,943 | 99.1% |

At 60 days, new records have LST ages 37–39 days (median 38). At 90 days, the next 61 per horizon are Rajpur records aged 85–87 days (median 86); 34 Rajpur cells per horizon still lack an approved record in the collected source period. In this sample, the 30-day and 32-day rules select the same prior observations. The age cap remains 32 days pending methodological approval; broader retention comes with increasingly stale thermal targets/features.

## 4. Temporal alignment and leakage review

All 11,952 forecast candidates were rechecked. Violations were zero for S2 availability after issue, prior-LST availability after issue, run availability after issue, ERA5 availability after issue, S2/prior-LST acquisition after issue, previous-LST timestamp equal to target, weather valid time after target, and mismatch between nominal issue/horizon/target. The minimum accepted input availability margins to issue are: S2 +18.50 h, previous LST +241.71 h, ECMWF run +5.30 h, and ERA5 rainfall +0.30 h. `target_LST_Celsius` is the label and is excluded from predictors.

For the three observed targets, actual forecast model leads are 35, 59, and 83 hours for nominal 24, 48, and 72 hours because the selected run initializes earlier than issue. The selected initializations are Apr 2/Apr 1/Mar 31 at 18:00 UTC for the Apr 4 target; Apr 26/Apr 25/Apr 24 for Apr 28; and May 12/May 11/May 10 for May 14. The corresponding conservative run-availability bound is initialization +6 h. All runs pass that bound before issue. These are modeled bounds; Open-Meteo does not expose actual publication timestamps per individual run.

Forecast valid weather time is the preceding UTC hour for the Landsat target, so it is always before target. Target-to-valid-time difference is 17.858–18.273 minutes (median 17.870 minutes). A documented `<60 minute` tolerance is appropriate for hourly forecast resolution; the alignment check now rejects any difference of an hour or more and disallows future valid times. The selected hour is the floor hour, not a nearest-hour match that could choose future weather.

Satellite generation time +24 h and ERA5 valid time +120 h remain conservative availability estimates, not observed per-record publication logs. For historical monitoring, the S2 as-of join now requires both acquisition and estimated availability at/before target; its timely-match availability margin is 66.50–717.74 h. The pipeline retains the assumptions explicitly rather than presenting them as measured publication timestamps.

## 5. Pilot API and data consistency

Open-Meteo Previous Runs exposes `previous_day1/2/3` fixed 24/48/72-hour offsets relative to a valid time; it does not supply an individual initialization or publication timestamp. It is not used as exact-run forecast data. The selected archive is explicit `ecmwf_ifs` Single Runs, not `best_match` or a blend of models. Official docs state this archive begins 2024-03-14, uses six-hour initialization cycles, and typical global run delivery is 4–6 hours after initialization; init+6 h is used as a conservative bound, not an exact publication time. In 34 monthly probes from the first available date to Dec 2026, each of the 12 variable×lead combinations was non-null (408/408 sample checks).

Official links: [Open-Meteo Single Runs API](https://open-meteo.com/en/docs/single-runs-api), [Historical Forecast API](https://open-meteo.com/en/docs/historical-forecast-api), and [pricing/usage terms](https://open-meteo.com/en/pricing). The free endpoint is for non-commercial use, has published request limits, and requires CC BY attribution. Confirm the intended project use remains within those terms before a large collection.

## 6. 2018–2026 catalog and collection feasibility

GEE metadata query coverage is 2018-01-01 through 2026-12-10 (2026 is YTD, not a complete year). The study-region union returned:

| Year | S2 granules | S2 unique dates | Landsat 8 scenes | Landsat 9 scenes | Landsat total scenes/dates |
|---:|---:|---:|---:|---:|---:|
| 2018 | 59 | 33 | 23 | 0 | 23 |
| 2019 | 146 | 73 | 19 | 0 | 19 |
| 2020 | 144 | 72 | 21 | 0 | 21 |
| 2021 | 146 | 73 | 21 | 3 | 24 |
| 2022 | 142 | 71 | 21 | 21 | 42 |
| 2023 | 148 | 73 | 19 | 22 | 41 |
| 2024 | 149 | 73 | 23 | 20 | 43 |
| 2025 | 181 | 86 | 18 | 20 | 38 |
| 2026 through Dec 10 | 168 | 83 | 20 | 21 | 41 |
| **Total** | **1,283** | **637** | **185** | **107** | **292** |

If all source dates/scenes are sampled over all 2,400 cells, expected raw cell rows are 1,528,800 S2 and 700,800 Landsat, 2,229,600 combined. The current raw S2 pilot averages 292 bytes/row and Landsat 174 bytes/row; a like-for-like CSV projection is about 446 MB S2 + 122 MB Landsat. A practical local disk allocation of **at least 2 GB** is advised to hold these raw files plus cleaned, integrated, temporary and checkpoint data; the pilot processed artifacts currently occupy 61.7 MB. This is an estimate based on the pilot format, not a measured full export.

Monthly batching from Jan 2018 through Dec 2026 would be 108 months per dataset. Existing verified pilot exports cover Jan–Jun 2025, so the plan requires 102 new S2 and 102 new Landsat monthly batches (204 new monthly batches total), with checkpoint hashes reused for the existing pilot months. Existing batching is sequential, checkpointed in SQLite, monitored, bounded-retry, recursively splits memory-failing batches, validates and retrieves local Drive files. The six verified S2 v4 batches completed in 6m29s end-to-end and six Landsat batches in 2m51s; naive linear scaling gives about 2h39m for 204 batches. A practical planning range is **3–6 hours of active batch/monitor/retrieve work**, plus calendar time for unpredictable GEE queueing and any retries. This is an extrapolation from one six-month pilot, not a service guarantee. No full-history tasks were submitted.

Weather feasibility and limits:

- ERA5 historical weather at six regional coordinates for 2018–2026-12-10 is roughly 473,328 hourly region rows (9-year inclusive range, 78,888 hours × six regions; shared snapped grid values do not make six independent observations). Four fields are needed. The pilot's verified Mar 17–Jun 30 2025 ERA5 rows should be reused.
- If fetched in ≤14-day windows per coordinate, a conservative estimate is about 1,410 location-window request equivalents; monthly windows would be 648 raw requests (six regions ×108 months), though Open-Meteo may count long/multivariable requests as multiple equivalents. Both are below the published 300,000/month free tier, subject to per-day/hour/minute limits and non-commercial use. Archive freshness has an approximate five-day delay, so the last days near Dec 10 are not yet expected to be complete.
- For exact-run forecast candidates, the 2018–2026 Landsat catalog has 122 target dates in 2024–2026. Three horizons × six distinct regional locations gives a conservative upper bound of 2,196 unique point/run requests before cache reuse; actual calls should be lower where cells/targets share a six-hour run. The existing Open-Meteo client caches a full run response by model/location/run. Monthly archive probes are separate and are not part of this forecast extraction estimate.
- No exact ECMWF IFS Single Runs archive exists before 2024-03-14 in the documented endpoint. Accounting for 72h horizon and conservative 6h availability, exact-run point-in-time candidates begin only around 2024-03-17 (cycle-dependent). Thus the 2018–Mar 2024 Landsat observations may support historical monitoring but cannot support this same exact-run 24/48/72h task with the selected archive. Do not backfill them from Previous Runs or another model while claiming equivalence. A split dataset or alternative backfill method requires explicit methodology approval.

## 7. Decisions and next gate

Keep the current satellite QA thresholds, 32-day previous-LST cap, explicit ECMWF IFS model, ERA5 rainfall delay, and product-generation +24h availability assumption for now. Resolve the 2018–2024 forecast coverage boundary and whether to adopt a longer LST age after reviewing this report. Once the pilot dataset and quality report are approved, proceed with the authorized full historical collection plan, retaining the verified 2025 outputs; begin ML training only after a separate readiness/design review. Until then, no full collection or training should start.

## 8. Reproducibility and artifacts

- [Pilot quality report](pilot_quality_report.md) and [JSON metrics](pilot_quality_report.json)
- [Date-region Landsat QA breakdown](pilot_audit_landsat_by_date_region.csv)
- [Spatial verification](spatial_asset_verification.json), [S2 reference check](sentinel2_reference_check.json), [weather feasibility](weather_feasibility.json), [weather pilot QC](weather_pilot_qc.json)
- Automated checks: `.venv\Scripts\python.exe -m pytest -q --basetemp=.pytest_tmp -p no:cacheprovider` — **12 passed**.
