# Overfitting and generalization analysis

| model_name        | phase  | training_MAE_Celsius | validation_MAE_Celsius | absolute_MAE_gap_Celsius | validation_to_training_MAE_ratio | training_R2 | validation_R2 |
| ----------------- | ------ | -------------------- | ---------------------- | ------------------------ | -------------------------------- | ----------- | ------------- |
| linear_regression | phase1 | 1.050                | 2.661                  | 1.612                    | 2.536                            | 0.965       | 0.766         |
| linear_regression | phase2 | 1.119                | 2.534                  | 1.415                    | 2.264                            | 0.961       | 0.791         |
| random_forest     | phase1 | 0.111                | 3.725                  | 3.614                    | 33.507                           | 0.999       | 0.479         |
| random_forest     | phase2 | 0.392                | 2.966                  | 2.574                    | 7.565                            | 0.994       | 0.659         |
| xgboost           | phase1 | 0.244                | 2.455                  | 2.212                    | 10.079                           | 0.998       | 0.757         |
| xgboost           | phase2 | 0.244                | 2.455                  | 2.212                    | 10.079                           | 0.998       | 0.757         |

Compare MAE gap and ratio with acquisition consistency. A smaller gap does not prove improvement; underfit and seasonal distribution shift are plausible. Limited acquisition counts constrain all inference.
