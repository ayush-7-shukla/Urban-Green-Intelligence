# ML Phase 1 completion

## Scope completed

Initial persistence and historical climatology baselines and Linear Regression, Random Forest, and XGBoost were trained/evaluated on the authorized train and validation partitions. No test predictions or metrics were produced. No tuning, deployment, hazard labels, backend/frontend/database work, or full retraining was performed.

## Data and model setup

- Training: 94,829 rows across 21 acquisitions; validation: 20,078 rows across 7 acquisitions.
- Effective predictors: NDVI, NDBI, NDWI, elevation_m, previous_LST_Celsius, LST_age_days, satellite_index_age_days, forecast_air_temperature, forecast_solar_radiation, forecast_cloud_cover, lagged_7day_rainfall_mm, month, forecast_horizon_hours. The constant precipitation feature and exactly redundant lead feature were excluded; identifiers and coordinates were not used as predictors.
- Models were fitted sequentially with one worker because available memory was constrained.
- Random seed: 42; resource snapshot: `{"cpu_count": 12, "total_memory_gb": 7.711, "available_memory_gb": 0.628, "memory_load_percent": 91, "worker_limit": 1}`.

## Validation comparison

| validation_rank | model_name             | records | acquisitions | validation_MAE_Celsius | validation_RMSE_Celsius | validation_R2 | validation_bias_Celsius | median_absolute_error_Celsius | p90_absolute_error_Celsius | max_absolute_error_Celsius | within_1C_pct | within_2C_pct | within_3C_pct | acquisition_balanced_MAE_Celsius | acquisition_balanced_RMSE_Celsius | common_cohort_MAE_Celsius | persistence_skill | climatology_skill | absolute_MAE_improvement_vs_persistence_Celsius | absolute_MAE_improvement_vs_climatology_Celsius | training_rows | validation_rows_available | training_runtime_seconds | model_size_bytes | common_validation_records | common_validation_acquisitions |
| --------------- | ---------------------- | ------- | ------------ | ---------------------- | ----------------------- | ------------- | ----------------------- | ----------------------------- | -------------------------- | -------------------------- | ------------- | ------------- | ------------- | -------------------------------- | --------------------------------- | ------------------------- | ----------------- | ----------------- | ----------------------------------------------- | ----------------------------------------------- | ------------- | ------------------------- | ------------------------ | ---------------- | ------------------------- | ------------------------------ |
| 1               | historical_climatology | 20078   | 7            | 1.6757                 | 1.9133                  | 0.9076        | -0.6116                 | 1.6527                        | 2.8693                     | 8.9021                     | 25.8791       | 63.5920       | 92.5889       | 1.5436                           | 1.6657                            | 1.6757                    | 0.8040            | 0.0000            | 6.8741                                          | 0.0000                                          | 0             | 20078                     | 3.4577                   | 331339           | 20078                     | 7                              |
| 2               | xgboost                | 20078   | 7            | 2.4552                 | 3.1003                  | 0.7575        | -1.9328                 | 2.0958                        | 5.3298                     | 8.6357                     | 31.8856       | 48.5407       | 62.6058       | 2.3724                           | 2.5718                            | 2.4552                    | 0.7128            | -0.4652           | 6.0946                                          | -0.7795                                         | 94829         | 20078                     | 4.9570                   | 1957090          | 20078                     | 7                              |
| 3               | linear_regression      | 20078   | 7            | 2.6614                 | 3.0454                  | 0.7660        | -2.4447                 | 2.4979                        | 4.7984                     | 9.3884                     | 13.3230       | 35.5613       | 63.3828       | 2.2619                           | 2.5493                            | 2.6614                    | 0.6887            | -0.5882           | 5.8884                                          | -0.9857                                         | 94829         | 20078                     | 0.5552                   | 2050             | 20078                     | 7                              |
| 4               | random_forest          | 20078   | 7            | 3.7252                 | 4.5436                  | 0.4791        | -2.1669                 | 3.0809                        | 7.6975                     | 12.4265                    | 15.9428       | 33.4346       | 48.9939       | 3.2839                           | 3.4927                            | 3.7252                    | 0.5643            | -1.2231           | 4.8246                                          | -2.0495                                         | 94829         | 20078                     | 136.8331                 | 269827009        | 20078                     | 7                              |
| 5               | persistence            | 20078   | 7            | 8.5498                 | 9.5924                  | -1.3219       | -8.5476                 | 10.1971                       | 13.0819                    | 16.8155                    | 1.8079        | 7.5605        | 19.9871       | 7.2580                           | 7.3310                            | 8.5498                    | 0.0000            | -4.1023           | 0.0000                                          | -6.8741                                         | 94829         | 20078                     | 0.0003                   | 0                | 20078                     | 7                              |

Selected validation model: **historical_climatology**. See detailed comparison and error reports.

## Runtime

| method                 | seconds  | artifact_bytes |
| ---------------------- | -------- | -------------- |
| persistence            | 0.0003   | 0              |
| historical_climatology | 3.4577   | 0              |
| linear_regression      | 0.5552   | 2050           |
| random_forest          | 136.8331 | 269827009      |
| xgboost                | 4.9570   | 1957090        |

## Artifacts

Prediction CSVs are under `data/predictions/ml_phase1/`; fitted artifacts and manifests under `models/ml_phase1_v1/`; metrics and figures under `reports/ml_phase1/` and `reports/figures/ml_phase1/`. Figures generated: 22.

## Gate

The project stops after this approved ML Phase 1. The model outputs and quality report are ready for user review. Test-set prediction or evaluation and further modeling remain outside this phase.

All model selection and reported performance use validation only. The held-out test partition was not loaded into model fitting, prediction, or metric calculations. Results are experimental and do not establish operational readiness.
