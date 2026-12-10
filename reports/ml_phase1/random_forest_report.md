# Random forest

## Configuration

- Class: `RandomForestRegressor`
- Parameters: `{"max_depth": 15, "max_features": 1.0, "min_samples_leaf": 3, "min_samples_split": 5, "n_estimators": 200, "n_jobs": 1, "random_state": 42}`
- Runtime: 136.83 seconds; artifact size: 269,827,009 bytes.
- Validation reload equivalence: {"file_path": "models/ml_phase1_v1/random_forest.joblib", "sha256": "f1b4df22cf0147d2f934b814c061619552d236c14d347a8450cd1cecbad8aaf7", "size_bytes": 269827009, "reload_prediction_match": true, "max_absolute_reload_delta": 0.0}

## Metrics

| validation_rank | model_name    | records | acquisitions | validation_MAE_Celsius | validation_RMSE_Celsius | validation_R2 | validation_bias_Celsius | median_absolute_error_Celsius | p90_absolute_error_Celsius | max_absolute_error_Celsius | within_1C_pct | within_2C_pct | within_3C_pct | acquisition_balanced_MAE_Celsius | acquisition_balanced_RMSE_Celsius | common_cohort_MAE_Celsius | persistence_skill | climatology_skill | absolute_MAE_improvement_vs_persistence_Celsius | absolute_MAE_improvement_vs_climatology_Celsius | training_rows | validation_rows_available | training_runtime_seconds | model_size_bytes | common_validation_records | common_validation_acquisitions |
| --------------- | ------------- | ------- | ------------ | ---------------------- | ----------------------- | ------------- | ----------------------- | ----------------------------- | -------------------------- | -------------------------- | ------------- | ------------- | ------------- | -------------------------------- | --------------------------------- | ------------------------- | ----------------- | ----------------- | ----------------------------------------------- | ----------------------------------------------- | ------------- | ------------------------- | ------------------------ | ---------------- | ------------------------- | ------------------------------ |
| 4               | random_forest | 20078   | 7            | 3.7252                 | 4.5436                  | 0.4791        | -2.1669                 | 3.0809                        | 7.6975                     | 12.4265                    | 15.9428       | 33.4346       | 48.9939       | 3.2839                           | 3.4927                            | 3.7252                    | 0.5643            | -1.2231           | 4.8246                                          | -2.0495                                         | 94829         | 20078                     | 136.8331                 | 269827009        | 20078                     | 7                              |

## Interpretation

Validation ranking is descriptive and based on held-out validation acquisitions. Feature importance or coefficients are associations within this fitted model, not causal effects.

All model selection and reported performance use validation only. The held-out test partition was not loaded into model fitting, prediction, or metric calculations. Results are experimental and do not establish operational readiness.

Feature importance is saved under `models/ml_phase1_v1/` and is not a causal explanation.
