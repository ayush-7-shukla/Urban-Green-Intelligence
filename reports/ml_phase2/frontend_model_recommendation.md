# Frontend model recommendation

- **Best overall forecasting method on the external validation cohort:** historical_climatology. This is a descriptive validation result; climatology is allowed to remain strongest.
- **Best experimental ML model:** ridge_regression, selected using internal rolling-origin acquisition-balanced MAE before external validation was accessed. Its external validation MAE is 2.592 °C.
- **Recommended ML demonstration model:** ridge_regression, chosen by the frozen internal selection rule, not by external validation.
- **Lightest saved Phase 2 ML model:** ridge_regression (1,890 bytes).

Frontend-ready offline artifacts are in `data/demo/ml_phase2/`. Inference is via `src/ml/inference.py`. Demonstration predictions are archived validation forecasts, not live future forecasts. Geometry assets were inspected separately; no new GEE export was started. Coverage varies by acquisition and does not imply valid data for all 2,400 cells.
