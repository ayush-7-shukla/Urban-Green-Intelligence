# Progress

## Current stage: Application Development Phase 1C complete; awaiting review

### Completed on 2026-12-10
- Verified six Dehradun regions, 2,400 permanent 100 m cells, EPSG:32644 and required spatial metadata.
- Completed approved 2018–2026 Sentinel-2, Landsat and ERA5 collection; integrated historical monitoring and 24/48/72-hour archived ECMWF IFS forecasts.
- Prepared the final 60-day cohort (147,706 rows), 32-day comparison (130,509), original 13-feature baseline, enhanced 15-feature candidate matrix, fallback cohort (35,178), full provenance master, chronological splits and manual-inspection samples.
- Confirmed `satellite_index_age_days` from issue/acquisition timestamps; standardized `month` in Asia/Kolkata; renamed the lagged ERA5 feature to `lagged_7day_rainfall_mm` in model-ready outputs.
- Audited the 168-hour ERA5 rainfall window, satellite/weather availability, source units/ranges, duplicate keys, missingness, target timing and estimated Landsat label availability for split boundaries.
- Generated feature schema, EDA, leakage, split, validation, preparation and manual review reports plus CSV/Parquet exports and SHA-256 manifest. Export reload and mapping checks pass.
- Automated suite: 26 passed, 0 failed.

### ML Phase 1 completed on 2026-12-10
- Following explicit user authorization, trained persistence and issue-time-safe historical climatology baselines plus Linear Regression, Random Forest and XGBoost using training only; comparisons and error analysis use validation only.
- Audited split integrity, feature variance/correlation, archive precipitation joins and temporal boundary sensitivity before fitting. Effective predictors exclude constant-zero selected-time precipitation and the exactly redundant forecast lead field; identifiers and coordinates are not predictors.
- Saved training/validation prediction exports, regression metrics, baseline skill, subgroup diagnostics, coefficients/importances, model files, model manifest and validation figures. Saved-model reloads are checked against the full validation matrix.
- Final verification: all 32 project tests pass (26 existing plus 6 Phase 1 tests); five new notebooks compile; 22 validation figures and all requested model/comparison reports are present.
- Test set remains untouched for model predictions and metric calculations. No tuning, test evaluation, backend/database/dashboard work, or full historical ML was performed.
- See `reports/ml_phase1/ml_phase1_completion_report.md`; phase now awaits user review before any next ML phase.

### Split and quality summary
Primary split groups all cells and horizons for each target acquisition: train 94,829 rows / 21 times; validation 20,078 / 7; test 32,799 / 7. Estimated label availability precedes the next split issue boundary; no target dates were purged. Test targets were excluded from feature-target EDA. The cohort contains only 35 independent target acquisitions, including one summer acquisition; this does not establish forecasting accuracy.

### Approval gate
ML Phase 1 is complete as explicitly authorized. Do not proceed to test-set evaluation, tuning, further model development or product implementation without a new approved phase.

Regenerate final outputs from existing processed files only: `python -m src.final_dataset_preparation`. This does not recollect satellite or weather data.


## ML Phase 2 direct optimization complete (2026-12-10)

- User authorized direct model optimization after Phase 1. Verified the train/validation data, manifest hashes, project virtual environment, feature allowlists, timestamps, and test lock; test values were not parsed.
- Completed 57 model configurations: LR 4, Ridge 24, RF 8 primary plus 3 feature/weight sensitivity, and XGBoost 15 primary plus 3 sensitivity; all used the same three expanding-window temporal folds. Search stayed within the 90-minute soft budget and wrote resumable per-fold checkpoints.
- Selected one frozen configuration for each direct model family using only internal acquisition-balanced OOF MAE. Final refits used 94,829 eligible training rows. External validation was evaluated only after configuration freeze.
- Validation: climatology MAE 1.676°C was best overall. XGBoost was the best ML method on that validation cohort (2.455°C); Ridge was the internally selected ML method (2.592°C validation MAE). Phase 2 improved Phase 1 LR and RF validation MAE, matched XGBoost, and did not beat climatology.
- All four saved models reproduced validation predictions exactly after reload. Six per-model validation CSVs, long-form predictions, dashboard-ready archived validation exports, 18 figures, completion/quality/viva reports, and five explanation notebooks are saved.
- Full tests: 51 passed, 0 failed, 0 skipped. The notebooks are unexecuted and use saved artifacts; notebook syntax/JSON is validated separately.
- Held-out test remains locked, with no predictions, metric calculation, target exploration, or test-driven preprocessing. Deferred: final test evaluation pending user approval and resolution of validation-to-test label-availability sensitivity; frontend/backend, deployment, hybrid/ensemble learning, SHAP and new data collection were not undertaken.

The earlier Phase 1 approval gate above is historical and is superseded by the user's Phase 2 authorization; the final-test approval gate remains active.


## Application Development Phase 1A — local acceptance complete (2026-12-10)

- Built and validated application catalog: 2,400 unique grid IDs, 400 per region; static elevation recovered for every grid using training/validation features and pre-test accepted historical records. Original IDs/areas/inside fractions are retained.
- Prepared all six archived validation methods: 120,468 model-record rows, 20,078 per model, three horizons, seven acquisitions; 0 unmatched grid IDs, 0 duplicate model-record keys, 522 actual supported regional/date/horizon/model combinations. Recommended demo is selected by coverage: Clement Town, 2026-05-17 05:17:34 UTC, 24-hour Ridge, 400/400 cells.
- Prepared 891,926 accepted Sentinel-2 observations (476 dates) through 2026-05-23; 183,271 accepted Landsat observations across 116 acquisitions through 2026-05-17. Monthly/yearly/seasonal summaries give acquisitions equal weight. Cutoff is exclusive 2026-05-25 00:00 UTC, derived from the split manifest's date-only earliest test target. No test rows/values were parsed.
- Generated 79 checksummed app artifacts, including the eight authoritative GeoJSON files, chart-ready data, genuine samples, model registry, map config, API specification and frontend requirements. Source dataset/model hashes did not change.
- The full project suite includes actual local geometry integration; final results are in `reports/app_phase1a/test_results.json`. `pip check` and compilation pass. No dependencies were added.
- EPSG:32644 polygon areas, centroid consistency, overlaps, region-specific subsets, grid catalog identity, and prediction-to-polygon joins pass. The Clement Town demo is 400/400 with a genuine archived-value preview.
- Phase 1A is complete and ready for manual review. Phase 1B FastAPI, React, PostGIS, live forecasting, ML retraining, and held-out test evaluation remain stopped pending explicit user approval.

### Geometry export schema correction (2026-12-10)

- User confirmed Earth Engine initialization and access to both assets in local PowerShell (6 regions, 2,400 grid features). The previous `['']` error came from reading region labels from `properties.region_name`; the source region asset uses `properties.name`. Grid asset names remain in `properties.region_name`.
- Updated the exporter with explicit canonical mapping, required-property validation, region assignment checks, and separate authentication/access/schema/retrieval/write error statuses. Added regression tests based on the verified source properties. Full suite: 82 passed, 0 failed, 0 skipped, including local geometry integration; `pip check` passes.
- Real local geometry integration is complete. No Earth Engine access is required for the acceptance checks, and the previous geometry blocker is resolved.

## Application Development Phase 1B — FastAPI backend complete (2026-12-10)

- Implemented a modular `/api/v1` backend for readiness, project metadata, authoritative geometry, archived forecasts, accepted vegetation, historical summaries, model analytics, and archived validation inference.
- Real artifacts served: 6 regions, 2,400 grid polygons (400 per region), 120,468 forecast records, 891,926 Sentinel-2 observations, 183,271 historical LST observations, and 6 registered methods.
- All four saved Phase 2 ML models replayed approved validation records within `1e-5 °C`; baselines are analytics-only. Locked test split was not parsed or exposed.
- Full suite: 89 passed, 0 failed, 0 skipped. Live Uvicorn smoke, Swagger/OpenAPI, `pip check`, and compilation passed. Byte checksum audit matched 128 manifest artifacts.
- Reports and actual response samples are saved under `reports/app_phase1b/` and `data/demo/backend_v1/`. React Phase 1C remains gated on approval.



## Application Development Phase 1C — React frontend complete (2026-12-10)

- Implemented six responsive React routes using actual `/api/v1` responses: overview; archived LST forecasting; accepted vegetation maps; six-method model analytics; historical acquisition-balanced analysis; and archived saved-model replay.
- Maps use the authoritative GeoJSON and permanent `grid_id` joins; no-data stays distinct from zero. Offline map is default and optional OpenStreetMap tiles are user-triggered. Exports use currently selected returned rows.
- Added backwards-compatible optional exact filters to the validation sample API (region, model, horizon, target, grid and record ID) so the Prediction Lab can retrieve the exact forecast record. Added a regression test and regenerated OpenAPI/actual endpoint examples.
- Browser QA opened all six routes against the current source backend. Recommended Clement Town/Ridge/24-hour example returned 400/400, actual route payload metrics matched saved response, accepted FRI NDVI showed 370/400 (92.5%), and the Prediction Lab replayed G100_2105_33510 at 36.778479 °C with a 0.00000000 °C stored-output difference. Browser console error check was empty.
- Frontend quality: strict TypeScript production build passed; focused Biome lint passed; 11 unit tests passed. Full project suite: 90 passed, 0 failed (one upstream Starlette/httpx deprecation warning).
- Updated API/OpenAPI and Phase 1C user, developer, methodology and decision documents. Full historical collection is unchanged; no test rows/targets were used, no model was trained, and no held-out test result was accessed.
- Phase 1C is ready for review. Stop before Phase 1D, deployment, full-history collection changes, or any ML/testing work that touches the held-out partition until explicitly approved.

## Application Phase 2 — historical threshold calibration frozen (2026-12-10)

- User explicitly authorized Heat Risk Classification and a minimal frontend redesign on `feature/heat-risk-minimal-ui`; preserved release tag/backup branch and main remain unchanged.
- Verified the cutoff from frozen split metadata: earliest validation issue `2026-01-22T05:18:33.033Z`. No archived validation prediction rows or derived classification results were opened before calibration was frozen.
- Used accepted annual Landsat LST only, requiring quality pass, finite temperature, acquisition strictly before cutoff, and `DATE_PRODUCT_GENERATED + 24 h` estimated availability strictly before cutoff. Collapsed duplicate grid/acquisition records by median.
- Froze shared study-area P50/P90 with acquisition-balanced weights and weighted inverse empirical CDF. DJF: 18.8519/24.7212°C (40 acquisitions, 2,400 grids, 55,091 records); MAM: 35.0807/42.8132°C (36, 2,400, 66,389); SON: 26.1133/32.9403°C (29, 2,400, 46,135). JJA has 4 acquisitions and is unavailable under the minimum-five rule; JJA classifications must return `no_data`.
- Added reproducible calibration code and cutoff/quantile/support tests. Focused tests: 6 passed. Artifacts and detailed support are under `data/app/heat_risk_v1/` and `reports/heat_risk_v1/`; methodology is documented in `docs/application/HEAT_RISK_METHODOLOGY.md`.
- After the calibration commit, classified only the 120,468 rows explicitly marked validation. The six methods cover seven target acquisitions; 0 grid IDs are unmatched to authoritative geometry. Detailed metrics, category errors, confusion tables, and figure are under `reports/heat_risk_v1/`.
- Added all seven `/api/v1/heat-risk/*` routes, bounded map/metric responses, exact archived selection validation, no-data handling, and summary denominator/count reconciliation. The actual Clement Town/Ridge/24 h/2026-05-17 archived example returns 400 cells: 0 low, 391 moderate, 9 high.
- Focused calibration/classifier/API suite: 16 passed, 0 failed (one upstream Starlette/httpx deprecation warning). Generated Heat Risk OpenAPI and backend report. Backend stage is ready for its incremental commit; frontend integration begins only after that checkpoint.
- Held-out test remains locked. No model retraining, new data collection, or modification of source scientific inputs occurred.

## Application Phase 2 — heat-risk classification and minimal UI (2026-12-10)

- Historical thresholds were calibrated and committed before validation classification (`2afa52c`); the backend classification API and validation evaluation were committed separately (`598fdad`). Both commits are on `feature/heat-risk-minimal-ui`; `main`, the backup branch, and v1.0 tag were not changed.
- Frozen shared thresholds: DJF P50/P90 18.8519/24.7212°C (40 acquisitions, 55,091 observations); MAM 35.0807/42.8132°C (36, 66,389); SON 26.1133/32.9403°C (29, 46,135). JJA has only four acquisitions and returns unavailable/no_data.
- The backend serves bounded heat-risk map, summary, grid detail, availability, thresholds, metrics, and confusion endpoints. Archived classification uses the existing 120,468 validation predictions only; held-out test content was not read.
- The primary interface is Overview, Heat Risk Forecast, Vegetation Monitoring, and Historical Trends, with Research & Analytics as the secondary area. Research evaluation, plots, temporal CV detail, feature importance, archived forecast details, and saved-model inference remain accessible. Distribution, scientific explanation, and historical row detail are progressive disclosures.
- Browser QA verified Clement Town (400/400; 0 low, 391 moderate, 9 high), backend cell thresholds, predicted-LST and retrospective-category layers, vegetation and historical pages, heat-risk research tables, responsive mobile layout, and archived Ridge replay (36.78°C; 0.00000000°C delta). Browser console error list was empty.
- Full Python suite passed (106 tests, one upstream Starlette/httpx deprecation warning); the focused heat-risk suite passed (16). Frontend tests passed (11), strict TypeScript/production build and lint passed. The 128/128 source SHA-256 audit and all required reports are complete.
- Frontend redesign checkpoint: `b126e77`; final integration checkpoint: `bbbf586`. Push and remote verification succeeded. Remote feature tip was `bbbf586c5aa38b4d3b207a32d903a43b12b6e1e4`; remote `main`, backup branch, and release tag remain at `281b1875efc5e2eedebddfcf83ad85ca16feda19`. Working tree is clean after the final documentation checkpoint; the feature branch was not merged.
- No source satellite/weather artifacts, frozen datasets, saved model binaries, original prediction artifacts, authoritative geometry, or locked test bytes were modified. No model training, test evaluation, full data collection, or merge was performed.
