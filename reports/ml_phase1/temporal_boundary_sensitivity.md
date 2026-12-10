# Temporal boundary and satellite-availability sensitivity

The existing split remains frozen. Label times use product generation plus a scenario buffer; these are estimated availability bounds rather than verified Earth Engine publication timestamps.

## Label boundary sensitivity

| assumed_landsat_generation_buffer_hours | boundary            | clearance_hours_positive_means_pass | affected_rows_requiring_purge | affected_target_acquisition_times | affected_target_times_utc        | next_split_earliest_issue_utc    |
| --------------------------------------- | ------------------- | ----------------------------------- | ----------------------------- | --------------------------------- | -------------------------------- | -------------------------------- |
| 24                                      | train_to_validation | 148.7572313888889                   | 0                             | 0                                 |                                  | 2026-01-22T05:18:33.033000+00:00 |
| 24                                      | validation_to_test  | 1.396943611111111                   | 0                             | 0                                 |                                  | 2026-05-22T05:17:45.997000+00:00 |
| 48                                      | train_to_validation | 124.75723138888888                  | 0                             | 0                                 |                                  | 2026-01-22T05:18:33.033000+00:00 |
| 48                                      | validation_to_test  | -22.603056388888888                 | 6188                          | 1                                 | 2026-05-17 05:17:34.218000+00:00 | 2026-05-22T05:17:45.997000+00:00 |
| 72                                      | train_to_validation | 100.75723138888888                  | 0                             | 0                                 |                                  | 2026-01-22T05:18:33.033000+00:00 |
| 72                                      | validation_to_test  | -46.60305638888889                  | 6188                          | 1                                 | 2026-05-17 05:17:34.218000+00:00 | 2026-05-22T05:17:45.997000+00:00 |

Under +48 h, 6,188 validation rows at target time(s) `2026-05-17 05:17:34.218000+00:00` would require purge before test. Under +72 h, 6,188 rows would require purge. The primary +24 h boundary passes with about 1 h 23 min 49 s of clearance. No split assignments were changed.

## Selected satellite input sensitivity

| assumed_satellite_generation_buffer_hours | source               | current_selected_input_unavailable_rows | affected_target_times | interpretation                                                                                                                                     |
| ----------------------------------------- | -------------------- | --------------------------------------- | --------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------- |
| 24                                        | Sentinel-2 indices   | 0                                       | 0                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 24                                        | previous Landsat LST | 0                                       | 0                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 48                                        | Sentinel-2 indices   | 17380                                   | 16                    | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 48                                        | previous Landsat LST | 3063                                    | 3                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 72                                        | Sentinel-2 indices   | 36859                                   | 18                    | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |
| 72                                        | previous Landsat LST | 7702                                    | 4                     | Counts current selected observation failing the stricter buffer; an older eligible observation could rescue some rows and was not reselected here. |

A stricter bound may require selecting an older available image. Counts above only flag the current selections; the approved +24 h input method and final datasets are unchanged.
