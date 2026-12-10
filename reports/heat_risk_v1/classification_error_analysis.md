# Heat-risk classification error analysis

This retrospective analysis uses the frozen thresholds and the archived validation partition only. It is not final held-out-test performance and did not alter thresholds or models.

- Validation model-record rows: 120,468; independently observed target acquisitions: 7.
- Classified rows: 120,468; unavailable/no-data rows: 0.
- High observed → moderate predicted: 20,105.
- High observed → low predicted: 1,179.
- Moderate observed → high predicted: 788.
- Misclassified records with either actual or predicted LST within 1°C of P50 or P90: 24,782 of 39,704 misclassifications.

## High-category errors by method

| model_name | classified_records | high_to_moderate | high_to_low | moderate_to_high | all_misclassifications |
|---|---|---|---|---|---|
| historical_climatology | 20078 | 3759 | 0 | 135 | 4500 |
| linear_regression | 20078 | 4388 | 0 | 0 | 5200 |
| persistence | 20078 | 3318 | 1053 | 3 | 12552 |
| random_forest | 20078 | 3016 | 126 | 126 | 7683 |
| ridge_regression | 20078 | 4386 | 0 | 1 | 5233 |
| xgboost | 20078 | 1238 | 0 | 523 | 4536 |

## By target season

| model_name | season | observed_category | predicted_category | records |
|---|---|---|---|---|
| historical_climatology | DJF | high | high | 222 |
| historical_climatology | DJF | high | moderate | 186 |
| historical_climatology | DJF | low | low | 186 |
| historical_climatology | DJF | moderate | low | 12 |
| historical_climatology | DJF | moderate | moderate | 21 |
| historical_climatology | MAM | high | high | 1131 |
| historical_climatology | MAM | high | moderate | 3573 |
| historical_climatology | MAM | low | low | 4851 |
| historical_climatology | MAM | low | moderate | 120 |
| historical_climatology | MAM | moderate | high | 135 |
| historical_climatology | MAM | moderate | low | 474 |
| historical_climatology | MAM | moderate | moderate | 9167 |
| linear_regression | DJF | high | high | 122 |
| linear_regression | DJF | high | moderate | 286 |
| linear_regression | DJF | low | low | 156 |
| linear_regression | DJF | low | moderate | 30 |
| linear_regression | DJF | moderate | low | 7 |
| linear_regression | DJF | moderate | moderate | 26 |
| linear_regression | MAM | high | high | 602 |
| linear_regression | MAM | high | moderate | 4102 |
| linear_regression | MAM | low | low | 4804 |
| linear_regression | MAM | low | moderate | 167 |
| linear_regression | MAM | moderate | low | 608 |
| linear_regression | MAM | moderate | moderate | 9168 |
| persistence | DJF | high | low | 408 |
| persistence | DJF | low | low | 186 |
| persistence | DJF | moderate | low | 33 |
| persistence | MAM | high | high | 741 |
| persistence | MAM | high | low | 645 |
| persistence | MAM | high | moderate | 3318 |
| persistence | MAM | low | low | 4971 |
| persistence | MAM | moderate | high | 3 |
| persistence | MAM | moderate | low | 8145 |
| persistence | MAM | moderate | moderate | 1628 |
| random_forest | DJF | high | high | 136 |
| random_forest | DJF | high | moderate | 272 |
| random_forest | DJF | low | low | 186 |
| random_forest | DJF | moderate | high | 4 |
| random_forest | DJF | moderate | low | 21 |
| random_forest | DJF | moderate | moderate | 8 |
| random_forest | MAM | high | high | 1834 |
| random_forest | MAM | high | low | 126 |
| random_forest | MAM | high | moderate | 2744 |
| random_forest | MAM | low | low | 4772 |
| random_forest | MAM | low | moderate | 199 |
| random_forest | MAM | moderate | high | 122 |
| random_forest | MAM | moderate | low | 4195 |
| random_forest | MAM | moderate | moderate | 5459 |
| ridge_regression | DJF | high | high | 116 |
| ridge_regression | DJF | high | moderate | 292 |
| ridge_regression | DJF | low | low | 157 |
| ridge_regression | DJF | low | moderate | 29 |
| ridge_regression | DJF | moderate | low | 7 |
| ridge_regression | DJF | moderate | moderate | 26 |
| ridge_regression | MAM | high | high | 610 |
| ridge_regression | MAM | high | moderate | 4094 |
| ridge_regression | MAM | low | low | 4801 |
| ridge_regression | MAM | low | moderate | 170 |
| ridge_regression | MAM | moderate | high | 1 |
| ridge_regression | MAM | moderate | low | 640 |
| ridge_regression | MAM | moderate | moderate | 9135 |
| xgboost | DJF | high | high | 10 |
| xgboost | DJF | high | moderate | 398 |
| xgboost | DJF | low | low | 186 |
| xgboost | DJF | moderate | low | 19 |
| xgboost | DJF | moderate | moderate | 14 |
| xgboost | MAM | high | high | 3864 |
| xgboost | MAM | high | moderate | 840 |
| xgboost | MAM | low | low | 4782 |
| xgboost | MAM | low | moderate | 189 |
| xgboost | MAM | moderate | high | 523 |
| xgboost | MAM | moderate | low | 2567 |
| xgboost | MAM | moderate | moderate | 6686 |

## Coverage by horizon and region

| model_name | forecast_horizon_hours | records | classified_records | unavailable_records | accuracy | high_category_recall |
|---|---|---|---|---|---|---|
| historical_climatology | 24 | 6693 | 6693 | 0 | 0.7759 | 0.2647 |
| historical_climatology | 48 | 6693 | 6693 | 0 | 0.7759 | 0.2647 |
| historical_climatology | 72 | 6692 | 6692 | 0 | 0.7759 | 0.2647 |
| linear_regression | 24 | 6693 | 6693 | 0 | 0.7370 | 0.1467 |
| linear_regression | 48 | 6693 | 6693 | 0 | 0.7651 | 0.2494 |
| linear_regression | 72 | 6692 | 6692 | 0 | 0.7209 | 0.0288 |
| persistence | 24 | 6693 | 6693 | 0 | 0.3749 | 0.1450 |
| persistence | 48 | 6693 | 6693 | 0 | 0.3749 | 0.1450 |
| persistence | 72 | 6692 | 6692 | 0 | 0.3748 | 0.1450 |
| random_forest | 24 | 6693 | 6693 | 0 | 0.5190 | 0.0053 |
| random_forest | 48 | 6693 | 6693 | 0 | 0.6404 | 0.5112 |
| random_forest | 72 | 6692 | 6692 | 0 | 0.6926 | 0.6397 |
| ridge_regression | 24 | 6693 | 6693 | 0 | 0.7354 | 0.1403 |
| ridge_regression | 48 | 6693 | 6693 | 0 | 0.7653 | 0.2617 |
| ridge_regression | 72 | 6692 | 6692 | 0 | 0.7174 | 0.0241 |
| xgboost | 24 | 6693 | 6693 | 0 | 0.7787 | 0.7553 |
| xgboost | 48 | 6693 | 6693 | 0 | 0.7813 | 0.7694 |
| xgboost | 72 | 6692 | 6692 | 0 | 0.7623 | 0.7488 |

| model_name | region_name | records | classified_records | unavailable_records | accuracy | high_category_recall |
|---|---|---|---|---|---|---|
| historical_climatology | Clement Town | 5000 | 5000 | 0 | 0.8512 | 0.0000 |
| historical_climatology | Clock Tower | 3630 | 3630 | 0 | 0.7215 | 0.4732 |
| historical_climatology | FRI | 2496 | 2496 | 0 | 0.7716 | 0.1186 |
| historical_climatology | ISBT | 4800 | 4800 | 0 | 0.7725 | 0.2027 |
| historical_climatology | Rajpur | 867 | 867 | 0 | 0.9412 | 0.0000 |
| historical_climatology | Rispana | 3285 | 3285 | 0 | 0.6858 | 0.1751 |
| linear_regression | Clement Town | 5000 | 5000 | 0 | 0.8422 | 0.0694 |
| linear_regression | Clock Tower | 3630 | 3630 | 0 | 0.5617 | 0.1258 |
| linear_regression | FRI | 2496 | 2496 | 0 | 0.7929 | 0.0056 |
| linear_regression | ISBT | 4800 | 4800 | 0 | 0.7546 | 0.1936 |
| linear_regression | Rajpur | 867 | 867 | 0 | 0.9435 | 0.0000 |
| linear_regression | Rispana | 3285 | 3285 | 0 | 0.6725 | 0.1623 |
| persistence | Clement Town | 5000 | 5000 | 0 | 0.4660 | 0.0052 |
| persistence | Clock Tower | 3630 | 3630 | 0 | 0.3347 | 0.2634 |
| persistence | FRI | 2496 | 2496 | 0 | 0.5529 | 0.0678 |
| persistence | ISBT | 4800 | 4800 | 0 | 0.3019 | 0.1390 |
| persistence | Rajpur | 867 | 867 | 0 | 0.3737 | 0.0000 |
| persistence | Rispana | 3285 | 3285 | 0 | 0.2521 | 0.0576 |
| random_forest | Clement Town | 5000 | 5000 | 0 | 0.6508 | 0.1823 |
| random_forest | Clock Tower | 3630 | 3630 | 0 | 0.6030 | 0.4234 |
| random_forest | FRI | 2496 | 2496 | 0 | 0.6847 | 0.5254 |
| random_forest | ISBT | 4800 | 4800 | 0 | 0.5694 | 0.2331 |
| random_forest | Rajpur | 867 | 867 | 0 | 0.4556 | 0.6667 |
| random_forest | Rispana | 3285 | 3285 | 0 | 0.6438 | 0.5643 |
| ridge_regression | Clement Town | 5000 | 5000 | 0 | 0.8406 | 0.0642 |
| ridge_regression | Clock Tower | 3630 | 3630 | 0 | 0.5606 | 0.1253 |
| ridge_regression | FRI | 2496 | 2496 | 0 | 0.7893 | 0.0169 |
| ridge_regression | ISBT | 4800 | 4800 | 0 | 0.7531 | 0.1951 |
| ridge_regression | Rajpur | 867 | 867 | 0 | 0.9319 | 0.0000 |
| ridge_regression | Rispana | 3285 | 3285 | 0 | 0.6740 | 0.1639 |
| xgboost | Clement Town | 5000 | 5000 | 0 | 0.7466 | 0.8247 |
| xgboost | Clock Tower | 3630 | 3630 | 0 | 0.7645 | 0.6023 |
| xgboost | FRI | 2496 | 2496 | 0 | 0.7151 | 0.7401 |
| xgboost | ISBT | 4800 | 4800 | 0 | 0.8171 | 0.8337 |
| xgboost | Rajpur | 867 | 867 | 0 | 0.3933 | 1.0000 |
| xgboost | Rispana | 3285 | 3285 | 0 | 0.9090 | 0.8713 |

## Acquisition support and accuracy

| model_name | target_acquisition_time_utc | records | classified_records | accuracy | high_category_recall |
|---|---|---|---|---|---|
| historical_climatology | 2026-01-25T05:18:33.033000Z | 207 | 207 | 0.9420 |  |
| historical_climatology | 2026-02-26T05:18:27.071000Z | 420 | 420 | 0.5571 | 0.5441 |
| historical_climatology | 2026-03-06T05:18:33.697000Z | 3675 | 3675 | 1.0000 |  |
| historical_climatology | 2026-03-22T05:18:22.777000Z | 108 | 108 | 1.0000 |  |
| historical_climatology | 2026-04-15T05:18:01.268000Z | 4407 | 4407 | 0.9517 | 0.9333 |
| historical_climatology | 2026-04-23T05:18:12.588000Z | 5073 | 5073 | 0.8504 | 0.2050 |
| historical_climatology | 2026-05-17T05:17:34.218000Z | 6188 | 6188 | 0.4619 | 0.2380 |
| linear_regression | 2026-01-25T05:18:33.033000Z | 207 | 207 | 0.8213 |  |
| linear_regression | 2026-02-26T05:18:27.071000Z | 420 | 420 | 0.3190 | 0.2990 |
| linear_regression | 2026-03-06T05:18:33.697000Z | 3675 | 3675 | 1.0000 |  |
| linear_regression | 2026-03-22T05:18:22.777000Z | 108 | 108 | 1.0000 |  |
| linear_regression | 2026-04-15T05:18:01.268000Z | 4407 | 4407 | 0.9244 | 0.0000 |
| linear_regression | 2026-04-23T05:18:12.588000Z | 5073 | 5073 | 0.8200 | 0.0000 |
| linear_regression | 2026-05-17T05:17:34.218000Z | 6188 | 6188 | 0.4132 | 0.1483 |
| persistence | 2026-01-25T05:18:33.033000Z | 207 | 207 | 0.8986 |  |
| persistence | 2026-02-26T05:18:27.071000Z | 420 | 420 | 0.0000 | 0.0000 |
| persistence | 2026-03-06T05:18:33.697000Z | 3675 | 3675 | 1.0000 |  |
| persistence | 2026-03-22T05:18:22.777000Z | 108 | 108 | 1.0000 |  |
| persistence | 2026-04-15T05:18:01.268000Z | 4407 | 4407 | 0.1389 | 0.0000 |
| persistence | 2026-04-23T05:18:12.588000Z | 5073 | 5073 | 0.0763 | 0.0000 |
| persistence | 2026-05-17T05:17:34.218000Z | 6188 | 6188 | 0.4134 | 0.1826 |
| random_forest | 2026-01-25T05:18:33.033000Z | 207 | 207 | 0.8986 |  |
| random_forest | 2026-02-26T05:18:27.071000Z | 420 | 420 | 0.3429 | 0.3333 |
| random_forest | 2026-03-06T05:18:33.697000Z | 3675 | 3675 | 1.0000 |  |
| random_forest | 2026-03-22T05:18:22.777000Z | 108 | 108 | 1.0000 |  |
| random_forest | 2026-04-15T05:18:01.268000Z | 4407 | 4407 | 0.7098 | 0.0000 |
| random_forest | 2026-04-23T05:18:12.588000Z | 5073 | 5073 | 0.2961 | 0.0000 |
| random_forest | 2026-05-17T05:17:34.218000Z | 6188 | 6188 | 0.5902 | 0.4518 |
| ridge_regression | 2026-01-25T05:18:33.033000Z | 207 | 207 | 0.8261 |  |
| ridge_regression | 2026-02-26T05:18:27.071000Z | 420 | 420 | 0.3048 | 0.2843 |
| ridge_regression | 2026-03-06T05:18:33.697000Z | 3675 | 3675 | 1.0000 |  |
| ridge_regression | 2026-03-22T05:18:22.777000Z | 108 | 108 | 1.0000 |  |
| ridge_regression | 2026-04-15T05:18:01.268000Z | 4407 | 4407 | 0.9240 | 0.0000 |
| ridge_regression | 2026-04-23T05:18:12.588000Z | 5073 | 5073 | 0.8127 | 0.0000 |
| ridge_regression | 2026-05-17T05:17:34.218000Z | 6188 | 6188 | 0.4150 | 0.1503 |
| xgboost | 2026-01-25T05:18:33.033000Z | 207 | 207 | 0.9082 |  |
| xgboost | 2026-02-26T05:18:27.071000Z | 420 | 420 | 0.0524 | 0.0245 |
| xgboost | 2026-03-06T05:18:33.697000Z | 3675 | 3675 | 1.0000 |  |
| xgboost | 2026-03-22T05:18:22.777000Z | 108 | 108 | 1.0000 |  |
| xgboost | 2026-04-15T05:18:01.268000Z | 4407 | 4407 | 0.7225 | 0.0000 |
| xgboost | 2026-04-23T05:18:12.588000Z | 5073 | 5073 | 0.6079 | 0.0000 |
| xgboost | 2026-05-17T05:17:34.218000Z | 6188 | 6188 | 0.8534 | 0.9520 |

The evidence comprises repeated spatial cells and three forecast horizons for each target acquisition; these are not independent temporal observations. Acquisition-balanced metrics are reported separately. The current external validation window does not contain summer target acquisitions, and JJA thresholds are unavailable due insufficient historical acquisition support.
