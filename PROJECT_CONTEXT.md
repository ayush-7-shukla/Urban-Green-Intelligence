# Project context

## Application Development Phase 1B (2026-12-10)

The approved local backend exposes `/api/v1` routes for readiness, project metadata/regions, immutable GeoJSON, observed archived forecasts, accepted Sentinel-2 values, prepared historical LST/vegetation summaries, model analytics and saved-model archived validation replay. It uses local read-only artifacts with a manifest/schema startup check, exact UTC forecast selection, bounded caches and lazy model loading. Four trained models replay validation predictions within `1e-5 °C`; the held-out test is not parsed or served. Phase 1B tests, reports and real response examples are in `backend/`, `reports/app_phase1b/`, and `data/demo/backend_v1/`. Backend and React Phase 1C are complete; Phase 1D remains gated on explicit approval.

## Objective
Build a reproducible geospatial data pipeline for vegetation monitoring and clear-sky daytime Landsat land surface temperature (LST) analysis and later forecasting. LST is not air temperature; heat hazard is not a complete human health risk assessment without exposure and vulnerability data.

## Study geography
Use the user's existing Earth Engine assets as authoritative: regions `projects/subtle-osprey-517216-v7/assets/Dehradun_Study_Regions`; permanent 100 m grid `projects/subtle-osprey-517216-v7/assets/Dehradun_Grid_100m`. Verified: six regions, 2,400 unique cells (400 per region), EPSG:32644 metadata and required grid properties. Preserve cell `inside_fraction`; do not recreate or alter assets.

## Data and periods
Pilot targets: 2025-04-01 inclusive to 2025-07-01 exclusive. Satellite lookback begins 2025-01-01. Weather pre-lookback starts 2025-03-17 to cover the maximum horizon plus the seven-day rainfall window and five-day ERA5 delay. Sentinel-2 SR Harmonized, Landsat 8/9 C2 L2, static SRTM elevation, Open-Meteo ERA5 historical weather and ECMWF IFS HRES Single Runs forecast data. Forecast horizons are 24, 48 and 72 hours.

## Weather archive method
Previous Runs API fixed offsets were verified for 12 variable/lead combinations, but those fields do not reveal an exact individual run or publication time. They are used only for feasibility. Forecast pilot features use the Single Runs API with explicit `ecmwf_ifs` model and run initialization; use run+6 hours as conservative availability. Historical weather uses explicit ERA5, with an estimated +120-hour availability bound. Current pilot coordinates all snap to one ERA5 grid point, so weather is coarse regional context, not independent 100 m data.

## Constraints and status
The pilot was approved for full historical collection. Use 60 days as the approved maximum previous-LST age, keep `LST_age_days` as a predictor, and preserve the 32-day baseline in `config/config_previous_lst_32d.yaml` and a parallel output subset. Avoid paid services and charges. Never fabricate daily LST or use future observations/weather as inputs. Keep raw satellite observation tables independent and document availability lags, time zones, coverage and spatial resolution. Full 2018–2026 satellite and ERA5 collection and final feature preparation are complete; exact-run forecasts use ECMWF IFS Single Runs only from the first eligible issue time per horizon. The primary final dataset has 147,706 rows with a 13-feature baseline and 15-feature candidate matrix. The 60/20/20 acquisition-time split has 94,829/20,078/32,799 rows and passed estimated label-availability boundary checks. ML Phase 1 and Phase 2 are complete using train-only temporal CV plus external validation only; the held-out test partition remains locked. See `reports/ml_phase2/ml_phase2_completion_report.md`, `reports/full_collection_report.md`, `reports/final_dataset_quality_report.md`, `reports/ml_readiness_report.md` and `PROGRESS.md`.

## Final preparation artifacts

`src/final_dataset_preparation.py` regenerates CSV/Parquet final tables from saved processed inputs. The full master retains 54 columns (15 candidate predictors, one target and 38 other identifier/provenance/split fields). `record_id` is used only for row mapping. The schema, EDA, leakage, split and validation reports are under `reports/`; `data/final/DATASET_MANIFEST.json` records file hashes and feature allowlists. The Phase 2 test suite passes 51 tests. Phase 1 artifacts remain under `models/ml_phase1_v1/`, `data/predictions/ml_phase1/` and `reports/ml_phase1/`; Phase 2 artifacts and reports are under `models/ml_phase2_v1/`, `data/predictions/ml_phase2/` and `reports/ml_phase2/`.


## ML Phase 2 status (2026-12-10)

Phase 2 completed with 94,829 training records across 21 acquisitions, three expanding-window folds, and 20,078 external validation records across seven acquisitions. Internal selection chose F13/W1 Ridge (alpha=1000; OOF acquisition-balanced MAE 2.154°C). Historical climatology remained best on validation (MAE 1.676°C); the best validation ML score was XGBoost (2.455°C). No test values were loaded or scored. `reports/ml_phase2/ml_phase2_completion_report.md` is the current source of truth. At the Phase 2 milestone only offline demo exports and inference helpers were prepared; the later Phase 1B backend and Phase 1C frontend are complete.


## Application Development Phase 1A (2026-12-10)

Phase 2 is frozen. Local application datasets now include a 2,400-ID grid catalog (400 cells in each of six regions), six-method validation predictions joined by stable IDs (120,468 rows), 522 observed region/date/horizon/model combinations, 891,926 accepted Sentinel-2 observations, 183,271 accepted pre-test Landsat observations, acquisition-balanced historical summaries, model analytics, chart exports, samples and a SHA-256 application manifest. A conservative date-only cutoff excludes all source observation dates on/after 2026-05-25 UTC, the date of the first held-out test acquisition; test partition rows and labels were not opened.

The existing GEE region and grid assets are exported locally as six region polygons, 2,400 grid polygons, and six exact region subsets. Local EPSG:32644 area, centroid, invalid-geometry, overlap, catalog, and prediction joins pass. Application Phase 1A was accepted before subsequent implementation; Phase 1B and Phase 1C are now complete. Production database, live forecast operation, hybrid models and test evaluation remain deferred. See `reports/app_phase1a/app_phase1a_completion_report.md`.

### Phase 1A geometry export status update (2026-12-10)

The source region-name property is `name`, while the grid-name property is `region_name`; exporter mapping was corrected accordingly. Local authoritative GeoJSON and polygon-to-prediction validation now pass. Final acceptance details and the test report are in `reports/app_phase1a/`.

## Application Development Phase 1C (2026-12-10)

Six React routes now consume actual local API payloads: overview, archived forecasts, vegetation, model analytics, historical summaries and archived prediction replay. The Prediction Lab exact-record handoff uses backwards-compatible optional filters on the validation sample route. Strict TypeScript build, focused Biome lint, 11 frontend tests and the full 90-test project suite pass. Live browser replay for a selected Ridge validation record matches the stored prediction. See `frontend/README.md`, `docs/application/FRONTEND_USER_GUIDE.md`, `docs/application/DEMO_WALKTHROUGH.md` and `reports/app_phase1c/`. No new collection or model training occurred; held-out test remains locked. Phase 1D is not started pending explicit approval.
