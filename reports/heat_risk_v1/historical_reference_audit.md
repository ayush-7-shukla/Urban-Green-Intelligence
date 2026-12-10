# Historical reference audit — Heat Risk v1

- Reference cutoff: `2026-01-22T05:18:33.033000+00:00` (earliest validation issue from frozen split metadata).
- Historical observations were calibrated before reading archived validation prediction rows or calculating validation classifications.
- Source rows across 9 annual accepted Landsat partitions: 197,463.
- Quality-passed rows: 197,463; finite LST rows: 197,463.
- Eligible rows strictly before both acquisition and estimated availability cutoffs: 174,924.
- Median-collapsed grid-acquisition observations: 174,924.
- Estimated availability is product generation time + 24 hours, following the existing project assumption.
- Eligibility requires both acquisition time `< cutoff` and estimated availability `< cutoff`; equality is excluded.
- Quality requires `quality_pass=true` and finite Celsius LST.
- Duplicate keys are median-collapsed by grid, region, and exact acquisition timestamp.

## Study-wide support by season

| Season | Acquisitions | Grids | Grid-acquisition observations | Historical range (UTC) | Status |
|---|---:|---:|---:|---|---|
| DJF | 40 | 2,400 | 55,091 | 2018-01-03T05:18:35.645000+00:00 to 2026-01-09T05:18:33.058000+00:00 | supported |
| MAM | 36 | 2,400 | 66,389 | 2018-03-08T05:18:05.478000+00:00 to 2025-05-14T05:17:51.485000+00:00 | supported |
| JJA | 4 | 2,400 | 7,309 | 2019-06-15T05:18:16.700000+00:00 to 2024-06-12T05:17:31.381000+00:00 | insufficient_historical_support |
| SON | 29 | 2,400 | 46,135 | 2018-10-02T05:18:11.954000+00:00 to 2025-11-22T05:18:45.614000+00:00 | supported |

Support requires at least five acquisitions, 100 distinct grids, and 500 collapsed grid-acquisition observations. These are engineering safeguards, not externally validated standards.
Regional support by season is in `seasonal_regional_support.csv`.

## Frozen threshold rule

Thresholds are shared across all regions and models. For each eligible acquisition, every retained grid observation receives weight `1 / number_of_grid_observations_in_that_acquisition`; therefore each acquisition contributes total weight 1. The weighted inverse empirical CDF is the smallest observed Celsius value whose cumulative weight is at least `q × total_weight`.

Unweighted linear-interpolation P50/P90 values are diagnostics only. No validation labels or validation metrics were used to select thresholds.

## Thresholds

| Season | P50 °C | P90 °C | Weighted status | Unweighted P50 °C | Unweighted P90 °C |
|---|---:|---:|---|---:|---:|
| DJF | 18.8519 | 24.7212 | supported | 19.4272 | 24.7293 |
| MAM | 35.0807 | 42.8132 | supported | 35.4710 | 43.0734 |
| JJA | unavailable | unavailable | insufficient_historical_support | 44.1695 | 46.7535 |
| SON | 26.1133 | 32.9403 | supported | 25.5637 | 31.9992 |

Any season below minimum support or with P50 >= P90 is unavailable and must classify as `no_data`. Thresholds are frozen before validation classification evaluation.
