# Final dataset validation report

- Primary accepted source records: 147,706; final master: 147,706.
- Required predictors and target missing values: 0.
- Duplicate forecasting keys: 0.
- Infinite values: 0.
- Invalid range/logical values: 0.
- Leakage violations: 0.
- Estimated label availability mapping missing rows: 0.
- No values were imputed, clipped, or deleted as statistical outliers. IQR target diagnostic outside fences (development only): 0.

The master retains candidate rejection details separately in the original processed candidate partitions; reason incidences: `{'missing_or_stale_previous_LST': 36762, 'archived_forecast_run_unavailable': 29063, 'missing_forecast_air_temperature': 29063, 'missing_forecast_solar_radiation': 29063, 'missing_forecast_precipitation': 29063, 'missing_forecast_cloud_cover': 29063, 'missing_or_stale_sentinel_indices': 59}`. Detailed column missingness is `data/final/metadata/UGI_Missingness_By_Column.csv`.

Export re-read verification: PASS across 44 manifest-listed files.

Automated test suite: **26 passed, 0 failed** (`pytest -q --basetemp=.pytest_tmp -p no:cacheprovider`).

## Source review of extreme and static values

The accepted target LST range is 12.2108–48.9086 °C. The minimum and maximum rows were traced to their processed Landsat source-image/grid records: 12.2108 °C is `1_LC08_146039_20260109` at `G100_2105_33511` (valid fraction 0.975, ST uncertainty 1.490 K); 48.9086 °C is `2_LC09_146039_20260525` at `G100_2154_33582` (valid fraction 1.0, ST uncertainty 1.626 K). Both match the accepted source values and pass the existing QA gate; neither was removed. The 2,400-cell static elevation file has no missing values and ranges from 587.6768 to 883.2017 m. No arbitrary temperature clipping or elevation rejection was introduced.
