# Prediction-to-geometry join report

- Actual join to authoritative local polygons: 120,468 method-specific rows; unmatched polygon IDs 0; region mismatches 0; row multiplication 0; duplicate model-record keys 0.
- Every prediction ID resolves to exactly one polygon. Static geometry remains separate from repeated forecast rows; no data were imputed.
- Demo scenario: Clement Town, ridge_regression, 24 hours, 2026-05-17T05:17:34.218000+00:00; 400/400 cells; genuine archived actual and predicted LST values are present. Forecast issue time(s): ['2026-05-16 05:17:34.218+00:00']; target time(s): ['2026-05-17 05:17:34.218+00:00']; interval(s): [24.0] h.
- Preview: `reports/figures/app_phase1a/clement_town_ridge_24h_archived_validation.png`.
