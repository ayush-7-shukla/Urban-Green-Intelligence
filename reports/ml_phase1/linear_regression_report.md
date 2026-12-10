# Linear regression

## Configuration

- Class: `sklearn Pipeline(StandardScaler fitted on training only + LinearRegression)`
- Parameters: `{}`
- Runtime: 0.56 seconds; artifact size: 2,050 bytes.
- Validation reload equivalence: {"file_path": "models/ml_phase1_v1/linear_regression.joblib", "sha256": "7a4f18eeda90750c15c365c222272ac72968ec3963265c87fa2efbcc72c8715d", "size_bytes": 2050, "reload_prediction_match": true, "max_absolute_reload_delta": 0.0}

## Metrics

| validation_rank | model_name        | records | acquisitions | validation_MAE_Celsius | validation_RMSE_Celsius | validation_R2 | validation_bias_Celsius | median_absolute_error_Celsius | p90_absolute_error_Celsius | max_absolute_error_Celsius | within_1C_pct | within_2C_pct | within_3C_pct | acquisition_balanced_MAE_Celsius | acquisition_balanced_RMSE_Celsius | common_cohort_MAE_Celsius | persistence_skill | climatology_skill | absolute_MAE_improvement_vs_persistence_Celsius | absolute_MAE_improvement_vs_climatology_Celsius | training_rows | validation_rows_available | training_runtime_seconds | model_size_bytes | common_validation_records | common_validation_acquisitions |
| --------------- | ----------------- | ------- | ------------ | ---------------------- | ----------------------- | ------------- | ----------------------- | ----------------------------- | -------------------------- | -------------------------- | ------------- | ------------- | ------------- | -------------------------------- | --------------------------------- | ------------------------- | ----------------- | ----------------- | ----------------------------------------------- | ----------------------------------------------- | ------------- | ------------------------- | ------------------------ | ---------------- | ------------------------- | ------------------------------ |
| 3               | linear_regression | 20078   | 7            | 2.6614                 | 3.0454                  | 0.7660        | -2.4447                 | 2.4979                        | 4.7984                     | 9.3884                     | 13.3230       | 35.5613       | 63.3828       | 2.2619                           | 2.5493                            | 2.6614                    | 0.6887            | -0.5882           | 5.8884                                          | -0.9857                                         | 94829         | 20078                     | 0.5552                   | 2050             | 20078                     | 7                              |

## Interpretation

Validation ranking is descriptive and based on held-out validation acquisitions. Feature importance or coefficients are associations within this fitted model, not causal effects.

All model selection and reported performance use validation only. The held-out test partition was not loaded into model fitting, prediction, or metric calculations. Results are experimental and do not establish operational readiness.

Coefficients in standardized and original units are saved in `models/ml_phase1_v1/linear_regression_coefficients.csv`.
