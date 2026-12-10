# Pilot data quality report

Pilot period: 2025-04-01 through (exclusive) 2025-07-01.

## Collection totals

| Dataset | Rows |
|---|---:|
| Sentinel-2 target-period rows | 36317 |
| Landsat target-period rows | 3984 |
| Historical monitoring rows | 3984 |
| Forecast candidates | 11952 |
| Forecast accepted | 5907 |
| Forecast rejected | 6045 |
| Historical weather rows | 15264 |

Historical weather model: `era5`. Effective distinct model grid points: 1.
Independent target acquisition times: 3.
Pilot readiness: Pipeline validation only: the pilot has 3 unique Landsat target acquisition times, too few to assess temporal generalization. Do not train a model from this pilot.

## Forecast retention

| Horizon (hours) | Candidate rows | Accepted rows | Target times | Regions |
|---:|---:|---:|---:|---:|
| 24 | 3984 | 1969 | 3 | 6 |
| 48 | 3984 | 1969 | 3 | 6 |
| 72 | 3984 | 1969 | 3 | 6 |

## Forecast retention by region

| Region | Horizon (hours) | Candidate rows | Accepted rows | Target times |
|---|---:|---:|---:|---:|
| Clement Town | 24 | 800 | 400 | 2 |
| Clement Town | 48 | 800 | 400 | 2 |
| Clement Town | 72 | 800 | 400 | 2 |
| Clock Tower | 24 | 778 | 390 | 2 |
| Clock Tower | 48 | 778 | 390 | 2 |
| Clock Tower | 72 | 778 | 390 | 2 |
| FRI | 24 | 711 | 379 | 2 |
| FRI | 48 | 711 | 379 | 2 |
| FRI | 72 | 711 | 379 | 2 |
| ISBT | 24 | 800 | 400 | 2 |
| ISBT | 48 | 800 | 400 | 2 |
| ISBT | 72 | 800 | 400 | 2 |
| Rajpur | 24 | 95 | 0 | 1 |
| Rajpur | 48 | 95 | 0 | 1 |
| Rajpur | 72 | 95 | 0 | 1 |
| Rispana | 24 | 800 | 400 | 2 |
| Rispana | 48 | 800 | 400 | 2 |
| Rispana | 72 | 800 | 400 | 2 |

## Rejection reasons

| Reason | Rows |
|---|---:|
| missing_or_stale_previous_LST | 6045 |

Forecast targets are actual valid Landsat observations. ERA5 history is retrospective context; only archived ECMWF individual runs are used for forecast weather inputs. Weather values are shared across cells on the same coarse model grid.
