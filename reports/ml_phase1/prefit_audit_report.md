# ML Phase 1 pre-fit audit

Status: PASS for the approved 60-day train/validation protocol. The held-out test partition was not parsed for model fitting, prediction or metric evaluation. Manifest-listed files were checked by streaming SHA-256; the boundary sensitivity scan reads only the master issue/availability fields required to quantify split clearance.

- Training: 94,829 rows and 21 target acquisitions.
- Validation: 20,078 rows and 7 target acquisitions.
- Candidate features are the preserved original 15-column matrix. The effective configuration is named `effective_13_features` and contains 13 predictors after the constant precipitation and redundant lead exclusions.
- Constants across train+validation: `['forecast_precipitation']`.
- The target, IDs, coordinates, raw timestamps and split labels are excluded from predictors; all feature matrices map one-to-one to metadata by unique `record_id`.
- Forecast lead relation `weather_forecast_lead_hours − forecast_horizon_hours = 11`: 0 mismatches.
- Required effective features and target: no missing or infinite values. Horizons are integer 24/48/72.

## Precipitation feature audit

Training and validation candidate precipitation values are each constant zero. Exact joins to normalized archived ECMWF IFS rows have 0 unmatched records and 0 value mismatches. The selected forecast valid hours have no nonzero precipitation values, while the full normalized weather archive includes 1,831 nonzero hourly values (maximum 14.4 mm). A sample hashed raw response independently reports {'verified': True, 'cache_file': 'data/raw/weather/cache/c33b37a6e8b41c1a0a3318c6069e7c1588d4e0768f4dc12852cc09ee1d878633.json', 'valid_time_utc': '2024-11-03T05:00', 'raw_response_value': 0.0, 'unit': 'mm', 'candidate_value': 0.0}. `src/weather.py` requests precipitation directly and transfers it without conversion; the raw cached response declares mm. This is genuine zero precipitation at selected target hours, not missing-to-zero filling or an extraction/unit conversion error. Clear-sky Landsat selection and the daytime target hour are plausible contributors; these data do not isolate their causal contributions. The constant feature is excluded from effective predictors and retained unchanged in the source datasets.

## Redundant forecast lead

The exact `horizon + 11` relationship holds for all development rows. Keep `forecast_horizon_hours`; preserve lead in provenance and exclude it from the initial predictor set.

## Temporal-boundary sensitivity

Product generation buffers are sensitivity assumptions; they are not observed publication timestamps.

| assumed_landsat_generation_buffer_hours | boundary            | clearance_hours_positive_means_pass | affected_rows_requiring_purge | affected_target_acquisition_times | affected_target_times_utc        | next_split_earliest_issue_utc    |
| --------------------------------------- | ------------------- | ----------------------------------- | ----------------------------- | --------------------------------- | -------------------------------- | -------------------------------- |
| 24                                      | train_to_validation | 148.7572313888889                   | 0                             | 0                                 |                                  | 2026-01-22T05:18:33.033000+00:00 |
| 24                                      | validation_to_test  | 1.396943611111111                   | 0                             | 0                                 |                                  | 2026-05-22T05:17:45.997000+00:00 |
| 48                                      | train_to_validation | 124.75723138888888                  | 0                             | 0                                 |                                  | 2026-01-22T05:18:33.033000+00:00 |
| 48                                      | validation_to_test  | -22.603056388888888                 | 6188                          | 1                                 | 2026-05-17 05:17:34.218000+00:00 | 2026-05-22T05:17:45.997000+00:00 |
| 72                                      | train_to_validation | 100.75723138888888                  | 0                             | 0                                 |                                  | 2026-01-22T05:18:33.033000+00:00 |
| 72                                      | validation_to_test  | -46.60305638888889                  | 6188                          | 1                                 | 2026-05-17 05:17:34.218000+00:00 | 2026-05-22T05:17:45.997000+00:00 |

A stricter +48 h or +72 h label-availability buffer affects the 6,188 validation records from 17 May 2026 at the frozen validation/test boundary. The original split remains unchanged; the primary +24 h policy passes.

Selected input source sensitivity under larger satellite buffers (train+validation only):

| assumed_satellite_generation_buffer_hours | source               | current_selected_input_unavailable_rows | affected_target_times | interpretation                                                                                                                                     |
| ----------------------------------------- | -------------------- | --------------------------------------- | --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| 24                                        | Sentinel-2 indices   | 0                                       | 0                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 24                                        | previous Landsat LST | 0                                       | 0                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 48                                        | Sentinel-2 indices   | 17380                                   | 16                    | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 48                                        | previous Landsat LST | 3063                                    | 3                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 72                                        | Sentinel-2 indices   | 36859                                   | 18                    | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 72                                        | previous Landsat LST | 7702                                    | 4                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |

These counts identify records whose currently selected source would violate a stricter buffer; they do not prove no older observation could replace it. No source observations were changed.
