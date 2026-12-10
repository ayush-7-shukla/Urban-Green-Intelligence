# Phase 2 validation model comparison

| model_name             | records | acquisitions | MAE_Celsius | RMSE_Celsius | R2     | bias_pred_minus_actual_Celsius | acquisition_balanced_MAE_Celsius | persistence_skill | climatology_skill |
| ---------------------- | ------- | ------------ | ----------- | ------------ | ------ | ------------------------------ | -------------------------------- | ----------------- | ----------------- |
| historical_climatology | 20078   | 7            | 1.676       | 1.913        | 0.908  | -0.612                         | 1.544                            | 0.804             | 0.000             |
| linear_regression      | 20078   | 7            | 2.534       | 2.879        | 0.791  | -2.404                         | 2.099                            | 0.704             | -0.512            |
| persistence            | 20078   | 7            | 8.550       | 9.592        | -1.322 | -8.548                         | 7.258                            | 0.000             | -4.102            |
| random_forest          | 20078   | 7            | 2.966       | 3.678        | 0.659  | -2.310                         | 2.354                            | 0.653             | -0.770            |
| ridge_regression       | 20078   | 7            | 2.592       | 2.935        | 0.783  | -2.460                         | 2.139                            | 0.697             | -0.547            |
| xgboost                | 20078   | 7            | 2.455       | 3.100        | 0.757  | -1.933                         | 2.372                            | 0.713             | -0.465            |

OOF model selection is documented in `cross_validation_summary.csv`. External validation is descriptive only.
