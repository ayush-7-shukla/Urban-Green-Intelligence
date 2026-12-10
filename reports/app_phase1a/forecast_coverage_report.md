# Forecast coverage report

- Mode: Archived validation forecast demonstration.
- 120,468 model-record pairs; 7 target acquisitions; horizons [24, 48, 72]; six methods.
- There are 522 supported region/date/horizon/model combinations; coverage ranges 0.2%–100.0% of expected 400 cells.
- Recommended coverage-only default: {'region': 'Clement Town', 'target_acquisition_time_utc': '2026-05-17T05:17:34.218000+00:00', 'horizon_hours': 24, 'model': 'ridge_regression', 'available_grid_cells': 400, 'coverage_pct': 100.0}.
- Missing grid cells are absent and represented by `missing_grid_cells`/coverage; none were filled.
