# Monthly evaluation summary — ML Phase 2

## Project objective and data

Urban Green Intelligence analyzes vegetation and daytime Landsat surface temperature in FRI, Clock Tower, ISBT, Rajpur, Clement Town and Rispana. It uses 2,400 permanent 100 m grid cells and Sentinel-2 NDVI/NDBI/NDWI, Landsat LST labels, elevation, delayed ERA5 rainfall, and archived ECMWF forecasts. The prepared dataset contains 147,706 forecast rows: 94,829 training, 20,078 validation and 32,799 test. These rows map to only 35 unique target acquisitions. The model predicts `target_LST_Celsius`, not air temperature or human risk.

## Phase 1 and reason for Phase 2

Phase 1 validation MAE was approximately 2.661°C Linear Regression, 3.725°C Random Forest and 2.455°C XGBoost. Training MAE was much lower for the trees, especially Random Forest, indicating overfit risk. Historical climatology was strongest at about 1.676°C. Therefore Phase 2 tests regularization, cyclic month encoding, acquisition-balanced weights and temporal CV without assuming ML will win.

## Method and actual result

Random row splits would mix neighboring grid cells and horizons from the same Landsat acquisition across folds. Phase 2 uses three expanding windows grouped by target acquisition, with the latest estimated label release required before each validation issue. It compares F13 with cyclical-month F14, row weighting W0 with acquisition-balanced W1, four regularized direct model families and limited candidate lists. Configurations are chosen by acquisition-balanced OOF MAE; external validation is evaluated once after the configurations are frozen. It remains separate from model selection.

The actual external validation result is summarized below (seven validation acquisitions). Best overall method: **historical_climatology**. Internally selected experimental ML candidate: **ridge_regression**. The test partition remains locked; a later review must resolve the narrow/negative strict availability boundary before final test scoring.

| Method | Phase 1 MAE (°C) | Phase 2 validation MAE (°C) | MAE improvement | RMSE (°C) | R² | Bias (°C) | Acquisition-balanced MAE (°C) | Climatology skill |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| historical climatology | 1.676 | 1.676 | -0.0% | 1.913 | 0.908 | -0.612 | 1.544 | +0.000 |
| persistence | 8.550 | 8.550 | +0.0% | 9.592 | -1.322 | -8.548 | 7.258 | -4.102 |
| linear regression | 2.661 | 2.534 | +4.8% | 2.879 | 0.791 | -2.404 | 2.099 | -0.512 |
| ridge regression | N/A | 2.592 | N/A | 2.935 | 0.783 | -2.460 | 2.139 | -0.547 |
| random forest | 3.725 | 2.966 | +20.4% | 3.678 | 0.659 | -2.310 | 2.354 | -0.770 |
| xgboost | 2.455 | 2.455 | -0.0% | 3.100 | 0.757 | -1.933 | 2.372 | -0.465 |

R² is not percentage accuracy. Climatology skill below zero means the method has higher MAE than historical climatology. Positive MAE improvement means lower Phase 2 error than Phase 1; zero means unchanged. Ridge has no Phase 1 counterpart.

## Model roles and next phase

Ridge penalizes large standardized coefficients; shallow/high-leaf Random Forests reduce tree complexity; XGBoost is constrained by depth and L1/L2 penalties. Feature importance is descriptive, not causal. Offline archived-validation predictions, model metrics, per-date coverage and inference code are ready to support subsequent dashboard development. No frontend or backend has been built, and there are no live predictions yet.

## Limitations

- Only 21 training acquisitions and seven external validation acquisitions; grid rows are not independent temporal observations.
- Several horizons share the same observed Landsat target. Summer/monsoon coverage is limited and season distribution shifts across time.
- Targets are clear-sky Landsat daytime LST, not daily max or near-surface air temperature. Weather inputs are coarse-grid.
- Previous LST may be stale; imagery and archived forecast publication times use conservative estimates.
- Validation-to-test clearance is only 1.40 h at the primary estimate and negative at stricter 48/72 h assumptions; future test evaluation requires a new leakage review.
- No final held-out test evaluation, operational daily forecasts, causal vegetation-cooling claim, or direct human heat-health risk estimate is made.

## Likely viva questions and answers

### 1. What is the project objective?

Connect satellite-derived vegetation indicators with forecasts of clear-sky daytime Landsat surface temperature across six Dehradun regions.

### 2. Why predict LST instead of air temperature?

Landsat supplies a spatially resolved surface radiometric temperature label; it is different from near-surface air temperature.

### 3. Why use satellite data?

It provides repeatable land-surface and vegetation observations over the study area.

### 4. What are NDVI, NDBI and NDWI?

They are spectral indices used here as vegetation, built-up/bare-surface, and water indicators.

### 5. Why 100 m grid cells?

The permanent grid provides stable, comparable spatial units while recognizing that Landsat thermal support is coarser than 100 m.

### 6. Why 147,706 rows but only 35 acquisitions?

Rows repeat spatial cells and forecast horizons for each acquisition; they are not 147,706 independent time observations.

### 7. Why avoid random splitting?

Rows from the same scene and adjacent cells could land in both sets and leak acquisition-specific patterns.

### 8. What is temporal cross-validation?

Train on earlier acquisition blocks, validate on later blocks, and expand the training history over successive folds.

### 9. What is overfitting?

A model learns training-specific detail and performs worse on later unseen acquisitions.

### 10. How does Ridge reduce overfitting?

It adds an L2 penalty that shrinks large standardized regression coefficients.

### 11. Why did Random Forest struggle?

The initial deep forest showed very low training error and much higher validation error, consistent with overfitting and limited temporal diversity.

### 12. How does XGBoost work?

It adds shallow decision trees sequentially, each correcting errors from earlier trees; regularization constrains complexity.

### 13. What is historical climatology?

A seasonal/grid or regional historical median available before the issue time; it is a strong non-ML benchmark.

### 14. Why can climatology outperform ML?

With few independent acquisitions and seasonal shift, stable historical medians can generalize better than fitted relationships.

### 15. What is MAE?

Mean absolute prediction error, in degrees Celsius here.

### 16. What is RMSE?

Square root of mean squared error; it penalizes large misses more heavily.

### 17. What does R² represent?

Variance-relative model fit on the evaluated cohort; it is not percentage accuracy.

### 18. What is prediction bias?

Mean predicted minus observed temperature; negative bias means average underprediction.

### 19. How do you prevent temporal leakage?

Group acquisition dates, enforce label availability before issue time, fit preprocessing inside each fold and never tune on external validation.

### 20. How will the model connect to a frontend?

A manifest-driven inference module loads the model, validates and orders features, predicts, and returns results with record IDs; the later app can join those IDs to geometry.

### 21. What are current system limitations?

Only 21 training and seven validation acquisitions, clear-sky labels, coarse weather, stale inputs and estimated availability delays; no final test evaluation or health-risk output.

### 22. Why use acquisition-balanced weights?

They reduce dominance from large scenes by assigning each acquisition equal total training weight.

### 23. Why cyclical month?

Sine/cosine encoding makes December and January adjacent in feature space.

### 24. Does feature importance prove vegetation cools the city?

No; importance is predictive association, not causal evidence.

### 25. Is the system making live daily forecasts?

No. The saved demonstration rows are archived validation forecasts; frontend and operational forecasting are future work.

