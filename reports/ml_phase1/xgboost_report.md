# XGBoost

## Configuration

- Class: `XGBRegressor`
- Parameters: `{"colsample_bytree": 0.8, "learning_rate": 0.05, "max_depth": 5, "n_estimators": 300, "n_jobs": 1, "objective": "reg:squarederror", "random_state": 42, "reg_lambda": 1.0, "subsample": 0.8, "tree_method": "hist"}`
- Runtime: 4.96 seconds; artifact size: 1,957,090 bytes.
- Validation reload equivalence: {"joblib": {"file_path": "models/ml_phase1_v1/xgboost.joblib", "sha256": "533f3cf8a4ec3738aef6fd4cc6b1e9a10b5ac5bd839024cd03437e8db4ba7d63", "size_bytes": 835930, "reload_prediction_match": true, "max_absolute_reload_delta": 0.0}, "native": {"file_path": "models/ml_phase1_v1/xgboost.json", "sha256": "c49a2f43e40c8a790bdf0675e9db9248fe3613ef350cd6818b59e8f05876cb10", "size_bytes": 1121160, "reload_prediction_match": true, "max_absolute_reload_delta": 0.0}}

## Metrics

| validation_rank | model_name | records | acquisitions | validation_MAE_Celsius | validation_RMSE_Celsius | validation_R2 | validation_bias_Celsius | median_absolute_error_Celsius | p90_absolute_error_Celsius | max_absolute_error_Celsius | within_1C_pct | within_2C_pct | within_3C_pct | acquisition_balanced_MAE_Celsius | acquisition_balanced_RMSE_Celsius | common_cohort_MAE_Celsius | persistence_skill | climatology_skill | absolute_MAE_improvement_vs_persistence_Celsius | absolute_MAE_improvement_vs_climatology_Celsius | training_rows | validation_rows_available | training_runtime_seconds | model_size_bytes | common_validation_records | common_validation_acquisitions |
| --------------- | ---------- | ------- | ------------ | ---------------------- | ----------------------- | ------------- | ----------------------- | ----------------------------- | -------------------------- | -------------------------- | ------------- | ------------- | ------------- | -------------------------------- | --------------------------------- | ------------------------- | ----------------- | ----------------- | ----------------------------------------------- | ----------------------------------------------- | ------------- | ------------------------- | ------------------------ | ---------------- | ------------------------- | ------------------------------ |
| 2               | xgboost    | 20078   | 7            | 2.4552                 | 3.1003                  | 0.7575        | -1.9328                 | 2.0958                        | 5.3298                     | 8.6357                     | 31.8856       | 48.5407       | 62.6058       | 2.3724                           | 2.5718                            | 2.4552                    | 0.7128            | -0.4652           | 6.0946                                          | -0.7795                                         | 94829         | 20078                     | 4.9570                   | 1957090          | 20078                     | 7                              |

## Interpretation

Validation ranking is descriptive and based on held-out validation acquisitions. Feature importance or coefficients are associations within this fitted model, not causal effects.

All model selection and reported performance use validation only. The held-out test partition was not loaded into model fitting, prediction, or metric calculations. Results are experimental and do not establish operational readiness.

Feature importance is saved under `models/ml_phase1_v1/` and is not a causal explanation.
