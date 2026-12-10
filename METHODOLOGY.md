# Methodology

## Status
The approved 2018–2026 source collection, feature integration, quality audit and ML-readiness review are complete. The authorized ML Phase 1 initial model comparison is complete on train/validation only. Test predictions and scores remain uncomputed. Satellite generation +24 h and ERA5 +120 h are conservative availability estimates, not measured per-record publication times.

## ML Phase 1
Train the specified persistence and historical-climatology baselines and Linear Regression, Random Forest, and XGBoost. Fit learned transformations and models on the chronological training split only; use validation only for initial comparison and descriptive diagnostics. The selected effective feature set has 13 predictors from the enhanced candidate matrix. Exclude forecast precipitation because it is constant zero at selected training/validation valid hours, and exclude `weather_forecast_lead_hours` because it exactly equals horizon plus 11 for every row. Exclude record IDs, grid IDs, region identifiers/names, latitude and longitude from predictors. Linear regression uses a `StandardScaler` fitted on training data. Random seeds and model configurations are in `models/ml_phase1_v1/training_configuration.yaml`; model and input hashes are in the manifest.

Historical climatology uses only quality-passed Landsat observations with acquisition time and conservative generated+24 h estimated availability no later than the earliest validation issue time. It uses median references with minimum counts and grid-month, grid-season, region-month, region-season, global-month, global-season fallback; unavailable references remain null. Validation comparison and skill use a common cohort where every method has a prediction. Report MAE, RMSE, R², signed bias, acquisition-balanced errors, horizon/region/acquisition/month/season groups, observation age and training-defined temperature bins. Coefficients and tree importances are descriptive, not causal. Models were fit sequentially with one worker due constrained available memory. There was no tuning or test evaluation. Full details and limitations are in `reports/ml_phase1/`.

## Study geography and grid
Use the existing region and 100 m grid assets only. The spatial verification queries six expected region names, required 2,400 grid metadata records, unique IDs, region assignments, 10,000 m² area properties, 100 m size properties, `inside_fraction`, and `centre_inside`. It transforms a sample of cell geometries into EPSG:32644 to verify projected cell area and compares projected centroids with the asset's `easting`/`northing`. The asset is not modified. All source sampling uses the full permanent grid, including boundary cells, with no clipping to the six original polygons.

## Sentinel-2 SR
Source: `COPERNICUS/S2_SR_HARMONIZED`. Preserve SCL classes 4, 5 and 6 (vegetation, non-vegetated/bare surfaces, water). Cloud, cirrus, cloud shadow, snow and invalid classes are excluded by retaining only those classes. This can discard some valid pixels and can still miss thin haze or residual cloud. Scale reflectance by 0.0001. Average 10 m B2/B3/B4/B8 into a shared 20 m EPSG:32644 processing grid before calculating indices; retain B11 at 20 m and use SCL at 20 m. Require a common validity mask for the five bands and all indices. The indices are NDVI=(B8−B4)/(B8+B4), NDBI=(B11−B8)/(B11+B8), and McFeeters NDWI=(B3−B8)/(B3+B8). A daily mosaic sorts granules by `system:index`, then applies Earth Engine's deterministic mosaic priority. Candidate granule IDs and min/max acquisition and generation times are saved. Each daily result has a full-grid valid pixel area divided by the complete 10,000 m² cell area; cleaned outputs require at least 0.80 coverage.

The source `GENERATION_TIME` records product generation, not proof of Earth Engine ingest or user-facing availability. Copernicus documentation reports L2A delivery within 8 hours; for forecast features, use generation time plus a conservative 24-hour extra ingestion buffer. This is deliberately conservative but is not a measured per-asset GEE publication time. Source product generation metadata remains in raw outputs.

## Landsat LST
Sources: Landsat 8/9 Collection 2 Tier 1 Level 2. Require `PROCESSING_LEVEL=L2SP`, so the ST product exists. Reject QA_PIXEL fill, dilated cloud, cirrus, cloud, shadow and snow (bits 0–5); reject QA_RADSAT terrain occlusion (bit 11). QA_RADSAT bits 9 and 10 are unused for Landsat 8/9 and are not treated as saturation flags. Use the ST_B10 band mask, ST_QA scale 0.01 K and a maximum uncertainty of 2 K, plus ST_CDIST scale 0.01 km and minimum cloud distance of 1 km. Convert stored ST_B10 using 0.00341802×DN+149 K, then subtract 273.15. These quality cutoffs are explicit pilot rules and will be reviewed against measured coverage. Spatial summaries use the distributed 30 m grid but represent resampled thermal observations with approximately 100 m native support; they do not imply independent 30 m thermal measurements. Scenes remain separate; no materially different acquisition times are composited. Use `DATE_PRODUCT_GENERATED` plus 24 hours as a conservative availability bound. It accounts for Level-2 generation metadata and an extra Earth Engine ingestion buffer, but the exact ingest time is not exposed here.

## Elevation
Use `USGS/SRTMGL1_003` once. Compute mean elevation and valid area fraction in each 100 m grid cell. Keep all 2,400 cells and report missing coverage.

## Weather products
All six provided region-center coordinates are sent to Open-Meteo, never 2,400 cell requests. In the pilot response, all six coordinates snapped to one ERA5 0.25° model grid point at 30.25°N, 78.00°E. Therefore they provide a shared regional weather series, not six independent measurements or 100 m weather.

Historical context uses explicit ERA5 (not `best_match`) for all four variables: temperature_2m (°C), shortwave_radiation (W/m²), precipitation (mm), cloud_cover (%). The pilot sample had all 48 hourly values per variable over April 1–2, 2025. Open-Meteo states ERA5 is updated daily with a 5-day delay. For a leakage-safe rainfall input at issue time `t`, include only hourly precipitation values whose estimated availability (`valid time + 120 h`) is no later than `t`; take the latest complete seven-day window ending at/before `t−120 h`. This means the feature is a five-day-stale but available ERA5 rainfall window, not the immediate prior week. Store exact window start/end and latest data availability time.

The approved full historical ERA5 table contains 469,440 hourly region rows from 2018-01-01 through 2026-12-04 inclusive. All six location series have 78,240 hourly rows and all four variables are complete. Dec 5–10 was excluded because those archive values were missing in the availability probe. The pilot's 15,264 verified rows were reused. The six location labels share coarse model-grid support and do not imply independent 100 m weather observations.

Forecast inputs use explicit ECMWF IFS HRES individual archived runs through the Single Runs API (`models=ecmwf_ifs`). This avoids `best_match` model switching. Open-Meteo says a global forecast run is generally distributed 4–6 hours after initialization, but does not provide exact publication timestamps for each historical run. Treat initialization + 6 h as a conservative availability bound. Define nominal `forecast_issue_time = target_time − horizon`; select the latest 6-hour-cycle run whose `initialization + 6 h <= issue`. Record initialization, estimated availability, actual forecast valid hour, and actual model lead separately. For weather matching, use the nearest preceding UTC hour at or before the Landsat target time (never a future hour); forecast precipitation is the model value for that preceding hourly step. `forecast_horizon_hours` is the issue-to-target interval, not necessarily the run-initialization-to-weather-valid interval.

Open-Meteo Previous Runs fields have documented fixed offsets: `_previous_day1`, `_previous_day2`, `_previous_day3` mean 24, 48, 72 hours before the valid time. They do not expose an individual run ID or exact run initialization/publication time. The endpoint is used for coverage verification only, not represented as exact-issue training data. For April 2025 at Clock Tower using `ecmwf_ifs025`, all 12 variable/offset fields had 720/720 non-null hourly values. The separate Single Runs API supplies the selected run timestamp.

Open-Meteo's free API is intended for non-commercial use and limited to 10,000 calls/day; data require CC BY 4.0 attribution. The pipeline writes attribution in weather rows and generated reports. No paid endpoint or account is used.

## Historical feasibility boundary
The GEE union catalog from 2018-01-01 through 2026-12-10 contains 637 Sentinel-2 dates (1,283 granules) and 292 Landsat dates/scenes. If sampled over all 2,400 cells this implies about 2,229,600 raw rows. Use 108 monthly windows per dataset, reusing the verified Jan–Jun 2025 exports; the remaining plan is 204 new monthly batches. The explicit ECMWF IFS Single Runs archive begins 2024-03-14, so the identical point-in-time forecast design is unavailable for earlier target dates. Historical monitoring has broader coverage; do not silently substitute Previous Runs or another model. See the audit report for annual catalog counts, rejection analysis, estimates and limitations.

For horizon `h`, a target is retained only when the selected run meets `initialization + 6 h <= target_time − h`, and its initialization is on/after the archive start. Each horizon therefore has its own earliest eligible issue/target cutoff. Normalized forecast weather rows retain the full returned run series separately from grid-cell candidate records.

Seasonal summaries use meteorological seasons: winter = December–February, spring = March–May, summer = June–August, and autumn = September–November. Counts are reported both as spatial rows and as unique acquisition timestamps/dates.

## Temporal leakage and matching
All internal timestamps are UTC; IST may be added for display only. Sentinel-2 uses latest acquisition no later than issue and estimated product availability no later than issue. Landsat prior inputs use the same conditions. Conservative source availability is product-generation timestamp plus 24 hours for each satellite. Apply maximum ages of 45 days for S2 and the approved 60 days for prior LST; preserve `LST_age_days` as a mandatory model feature and reject missing/stale sources without imputation. The original 32-day setting and a reproducible 32-day forecast subset are retained for sensitivity comparisons. The actual target is an observed valid Landsat LST sample. It is never used as an input, interpolated into a daily label, or filled from a future observation. Weather archived runs must have estimated release no later than issue. Automated checks compare each input availability timestamp to issue time.

### Sentinel-2 extraction edge case
  Daily granules are mosaicked while index, valid-pixel count and valid-area bands remain masked. Only after the daily mosaic is assembled are masked pixels zero-filled for sum/count reduction. This prevents a cloudy granule's fill values from covering valid pixels in an adjacent granule. Fill is extended beyond the scene footprint so reducers return explicit zero counts for grid cells outside data coverage. The single sum reducer preserves original band names (no `_sum` suffix). A zero count is exported as null and fails the quality gate; it is never imputed as a measured zero. Corrected batches use `data/raw/sentinel2_v4/`; earlier extractions are retained for audit and excluded from pilot cleaning. High-resolution aggregation allows up to 64 contributing pixels to accommodate reprojection alignment.

## Historical matching and limitations
Keep Sentinel-2, Landsat and weather source tables independent. Historical monitoring rows are anchored on actual Landsat observations and attach the most recent preceding Sentinel-2 indices within 45 days, static elevation, and explicitly retrospective ERA5 context. Forecast feature rows use per-grid actual LST target observations, one issue time and one horizon. Rejects retain reason codes. Correlation is descriptive, not causal; land-surface temperature is not air temperature or a complete human health risk measure.

## Pilot review limit
The completed April-June 2025 pilot contains 3,984 target-period Landsat grid-cell observations but only three unique target acquisition times (2025-04-04, 2025-04-28 and 2025-05-14) after the 80% coverage gate. Forecast candidates comprise 11,952 rows over three horizons; 5,907 pass all feature quality and availability checks. All 6,045 rejects are missing/stale previous-LST rows. This is enough to validate extraction, matching and leakage controls, but not enough temporal diversity to assess model generalization. Do not train a model from this pilot; await review and approval before full historical collection.
## Official source references

- [Sentinel-2 SR Harmonized Earth Engine catalog](https://developers.google.com/earth-engine/datasets/catalog/COPERNICUS_S2_SR_HARMONIZED)
- [Landsat 8 Collection 2 Level-2 Earth Engine catalog](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC08_C02_T1_L2)
- [Landsat 9 Collection 2 Level-2 Earth Engine catalog](https://developers.google.com/earth-engine/datasets/catalog/LANDSAT_LC09_C02_T1_L2)
- [USGS Landsat Level-2 product generation time frames](https://www.usgs.gov/landsat-missions/landsat-collection-2-level-2-science-products)
- [USGS Landsat Collection 2 QA bit definitions](https://www.usgs.gov/landsat-missions/landsat-collection-2-quality-assessment-bands)
- [Open-Meteo Previous Runs API](https://open-meteo.com/en/docs/previous-runs-api)
- [Open-Meteo Single Runs API](https://open-meteo.com/en/docs/single-runs-api)
- [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [Open-Meteo data license](https://open-meteo.com/en/license)


## Recorded stage: Spatial asset verification

Verified the existing region and grid asset properties without modifying either asset.


## Recorded stage: Sentinel-2 reference date

Exported and checked the single 2025-04-23 daily Sentinel-2 mosaic before larger batches.


## Recorded stage: Sentinel-2 pilot collection

Collected monthly Sentinel-2 batches from the pre-pilot lookback through June 2025 after the one-date reference check passed.


## Recorded stage: Sentinel-2 reference date

Exported and checked the single 2025-04-23 daily Sentinel-2 mosaic before larger batches.


## Recorded stage: Sentinel-2 reference date

Exported and checked the single 2025-04-23 daily Sentinel-2 mosaic before larger batches.


## Recorded stage: Sentinel-2 reference date

Exported and checked the single 2025-04-23 daily Sentinel-2 mosaic before larger batches.


## Recorded stage: Sentinel-2 pilot collection

Collected monthly Sentinel-2 batches from the pre-pilot lookback through June 2025 after the one-date reference check passed.


## Recorded stage: Sentinel-2 pilot collection

Collected monthly Sentinel-2 batches from the pre-pilot lookback through June 2025 after the one-date reference check passed.


## Recorded stage: Landsat pilot collection

Collected separate Landsat scene observations from the pre-pilot lookback through June 2025.


## Recorded stage: Static elevation collection

Extracted one SRTM summary per permanent grid cell.


## Recorded stage: Satellite quality filtering

Separated accepted satellite observations from rejected rows with explicit quality reasons.


## Recorded stage: Pilot dataset integration

Aligned independent satellite observations to actual Landsat target times and checked source availability against issue time.


## Recorded stage: Pilot dataset integration

Aligned independent satellite observations to actual Landsat target times and checked source availability against issue time.


## Recorded stage: Sentinel-2 reference date

Exported and checked the single 2025-04-23 daily Sentinel-2 mosaic before larger batches.


## Recorded stage: Landsat QA diagnostic extraction

Collected leave-one-mask-out pixel-area coverage diagnostics for the already verified January-June 2025 Landsat scenes; production QA thresholds were unchanged.


## Recorded stage: Pilot dataset integration

Aligned independent satellite observations to actual Landsat target times and checked source availability against issue time.


## Recorded stage: Full historical ERA5 collection

Collected explicit ERA5 in resumable location-month chunks through the latest complete archived day, reusing pilot rows and caching every API response.


## Recorded stage: Full historical satellite collection

Collected monthly Sentinel-2 v4 observations and Landsat 8/9 quality audit tables for 2018 through 2026; reused verified monthly checkpoints and preserved all raw outputs.


## Recorded stage: Full historical satellite quality filtering

Applied unchanged approved satellite QA gates and preserved rejected rows plus Landsat counterfactual coverage statistics.


## Recorded stage: Full satellite history and quality audit

Collected 108 monthly intervals per source for 2018–2026, reusing six verified Jan–Jun 2025 pilot exports per source. Applied the unchanged 0.80 valid-area threshold, preserved rejected rows and Landsat leave-one-mask-out QA coverage diagnostics, and wrote annual Parquet/CSV clean and rejected partitions. Sentinel-2 yielded 1,528,800 raw rows, 955,323 accepted rows, 573,477 rejected rows, and 637 distinct acquisition dates. Landsat yielded 700,800 raw rows, 197,463 accepted rows, 503,337 rejected rows, and 292 distinct acquisition dates. Both sources have zero duplicate source keys and cover all six regions.

Forecast integration uses only explicit `ecmwf_ifs` Single Runs and records initialization, conservative availability bound, valid time, and actual model lead. A requested historical run returning “not available” is recorded as unavailable; there is no model substitution. ERA5 remains the retrospective historical-weather source through 2026-12-04, not a forecast-time feature.


## Recorded stage: 2024–2025 historical feature integration

Integrated each accepted Landsat target with as-of Sentinel-2 indices, previous LST, lagged seven-day ERA5 rainfall, static elevation, and explicit ECMWF IFS Single Runs for eligible horizons. 2024 yielded 65,165 candidates and 28,979 accepted horizon rows; 2025 yielded 71,832 candidates and 58,482 accepted horizon rows. All leakage checks passed with zero violations in both years. Missing/stale prior-LST cases are retained in separately validated fallback candidate tables; no target labels are imputed. Exact archive run unavailability is preserved as a rejection reason. Forecast weather is normalized separately by location and selected run.


## Recorded stage: Full historical dataset integration

Aligned accepted observed Landsat targets with as-of Sentinel-2, ERA5 and explicit ECMWF IFS runs; created 60-day, 32-day and fallback candidate products.


## Recorded stage: Full historical reporting and ML readiness review

Reported actual full-collection counts, missingness, coverage, forecast eligibility, leakage checks, processing status and ML split feasibility without fitting a model.

## Completed historical collection and pilot readiness review

The 2018–2026 satellite history has 1,528,800 Sentinel-2 source rows (955,323 accepted) and 700,800 Landsat rows (197,463 accepted), with zero duplicate source keys. Six regions and all 2,400 permanent 100 m cells are retained. Historical ERA5 contains 469,440 hourly region rows through 2026-12-04 inclusive, with no missing values in the four collected variables.

Historical monitoring is aligned to accepted Landsat targets for all nine calendar years. Forecast integration uses explicit `ecmwf_ifs` Single Runs for 2024–2026 only: 147,706 accepted rows under the approved 60-day prior-LST rule, with a 130,509-row 32-day subset. Missing archived runs remain rejected at their selected exact initialization; no alternate model or run is substituted. All saved temporal-leakage counters are zero.

The final quality and ML-readiness reports describe missingness, regional/horizon coverage, archive limitations, rejection reasons and split feasibility. They are decision support only: no model fitting has begun.

## Final ML-ready data preparation (2026-12-10)

The processed 60-day accepted forecast rows were reloaded and checked against the 147,706-row source cohort. `satellite_index_age_days` was recomputed as issue time minus the selected Sentinel-2 acquisition, and month was standardized from target time in Asia/Kolkata. Both are known from source timestamps/calendar time and passed availability checks. `previous_7day_rainfall` is retained in master provenance and renamed to `lagged_7day_rainfall_mm` in feature matrices after confirming Open-Meteo ERA5 hourly precipitation units are mm. The implementation sums 168 hourly values over the open-left/closed-right interval `(issue − 12 days, issue − 5 days]`; the five-day cutoff is the estimated ERA5 delay.

The baseline 13 and enhanced 15 feature lists are explicit allowlists; the target is `target_LST_Celsius`. Master metadata and `record_id` are kept outside predictor selection. The 60/20/20 chronological split groups all cells and horizons for the same target acquisition. Target label readiness for boundaries uses the actual Landsat `DATE_PRODUCT_GENERATED` catalog property plus the existing conservative 24-hour buffer. This remains an estimate rather than observed public availability. Train, validation and test boundaries pass; no dates required purging. The alternative calendar-year manifest groups 2024, 2025 and 2026 separately.

EDA feature-target plots and associations use training plus validation only. The summer acquisition (10 June 2026) is in the test split and was excluded from development EDA. IQR fences are diagnostic only; no outliers are automatically removed. No learned preprocessing, heat-risk labels, model fitting or model evaluation is performed during this phase.


## ML Phase 2: direct-model optimization and temporal evaluation

The model target is daytime clear-sky Landsat `target_LST_Celsius`; this is land surface temperature, not air temperature or a health-risk label. Development used the original chronological 60/20/20 partition. The training data contained 94,829 records from 21 acquisitions; external validation contained 20,078 records from seven acquisitions. The 32,799-row test partition remained locked and was only integrity-checked through manifest file hashes.

Model selection used three expanding windows over acquisition timestamps: folds used 9/13/17 prior acquisitions and validated on the next four/ four/ four acquisitions (actual records grouped by target acquisition). Each training label's estimated availability (`DATE_PRODUCT_GENERATED + 24 h`) had to precede the earliest forecast issue in the fold validation window. No acquisitions were purged; temporal clearances were 448.875, 829.242 and 34.416 hours. The primary delay remains an estimate; 48/72-hour label-only sensitivities do not reconstruct predictor availability. The validation-to-test boundary remains unresolved under stricter delays.

F13 preserves the verified 13-feature order; F14 replaces integer month with deterministic sine/cosine terms. W0 uses ordinary row weights; W1 assigns inverse rows-per-acquisition weights normalized to mean one. We evaluated LR 4 configurations, Ridge 24 (alpha 0.01–1000 × F13/F14 × W0/W1), RF 8 controlled settings plus 3 feature/weight sensitivities, and XGBoost 15 settings plus 3 sensitivities, CPU-only and sequential. The XGBoost search used `hist`, CPU and fixed random seeds. Three temporal folds and acquisition-balanced OOF MAE drove selection; a 0.02°C tie tolerance prioritized F13, W0, lower complexity, then lower MAE. External validation was opened only after a selected configuration per family was frozen.

Final selected models were refit on all 94,829 training rows: LR F13/W1; Ridge F13/W1 alpha=1000; RF F13/W0 depth=8, 100 trees, leaf=50, split=100, max_features=0.5; XGBoost F13/W0 using the Phase 1 reference configuration. External validation comparison uses the shared complete cohort. The reported acquisition-balanced RMSE is the arithmetic mean of per-acquisition RMSE, preserving the existing metric definition. Historical climatology remained strongest overall. No hybrid learner, test evaluation, frontend, backend, deployment or SHAP study was performed.

Phase 2 files, feature and inference contracts, metrics, code versioning details, availability caveats and limitations are cataloged in `reports/ml_phase2/ml_phase2_completion_report.md`. The detailed experiment outputs are reproducible using `.venv` with `python -m src.ml.run_ml_phase2`; completed CV folds are checkpointed.


## Application data foundation — Phase 1A

Application-facing forecast records are sourced solely from the six Phase 2 validation prediction exports and join to validation features using unique `record_id`; grid metadata joins use `grid_id` with many-to-one validation. The full 120,468-row long table stays in one Zstandard-compressed Parquet file rather than thousands of partitions. Availability is derived from present unique grid cells per region, acquisition, horizon and method; denominator is 400 assigned cells. Missing cells remain absent and represented through explicit missing-count/coverage fields. The coverage-selected demo is Clement Town, 2026-05-17 05:17:34 UTC, Ridge Regression, 24 h, 400/400 cells. This is an archived validation example; actual LST is a retrospective outcome.

Accepted Sentinel-2 SR Harmonized annual observations and accepted Landsat observations are reused from existing processed partitions; no collection was started. All historical app-facing observations are cut off before 2026-05-25 00:00 UTC. This conservative day-level cutoff is derived only from the non-test split manifest's first test target date and avoids exposing test-date observations. Period summaries first calculate regional/acquisition means and then weight acquisitions equally in monthly, annual and seasonal aggregates. No missing month is imputed, and products are described as intermittent clear-sky daytime Landsat LST and satellite spectral indices. Indices are not percentages or direct ground measurements.

The grid catalog retains source `grid_id`, region assignment, EPSG:32644 projected center, WGS84 center, nominal 100 m cell size, 10,000 m² source area field and `inside_fraction`. The nominal 2,400-cell area is 24.0 km²; local projected polygon measurements and source region `area_km2` properties are reported separately. Boundary cells preserve their full polygons; `inside_fraction` is an estimate checked against local projected intersections with a 0.005 tolerance. The eight authoritative local WGS84 GeoJSONs pass geometry and join validation. No grid recreation or clipping was done.

The app registry separates baseline and trained models. It preserves historical climatology as the strongest validation benchmark, Ridge as internally selected experimental ML demonstration, and XGBoost as lowest row-level validation MAE among trained ML models. Feature importance retains separate coefficient, impurity and gain interpretation. The local API backend was implemented in the next application phase, and the React interface was completed in Phase 1C. PostGIS and test evaluation remain deferred.

## Application Phase 1A geometry source mapping update (2026-12-10)

The study-region Earth Engine asset stores the label in `name`; the grid asset stores it in `region_name`. The exporter maps canonical names while retaining source properties. All eight local GeoJSON files passed geometry, EPSG:32644 area/centroid, overlap, subset, catalog and archived-prediction join checks. The manifest covers all geometry files. The held-out test remains locked.

## Application API backend — Phase 1B

The local FastAPI service reads immutable Phase 1A manifest artifacts and saved Phase 2 models. Startup checks required files and small Parquet schemas without loading all histories/models. Geometry is served as authoritative WGS84 GeoJSON; map values are separate and joined by `grid_id`. Forecast retrieval requires an observed exact target and optionally exact issue time. Missing predictions remain absent with explicit coverage. Historical endpoints use prepared acquisition/month/year/season summaries. Archived replay uses registered validation records, trained model artifacts and the existing F13 transformation; actual target LST is excluded from predictors and response. The API binds locally, makes no external calls and cannot trigger collection or training. The held-out test remains locked.

## Application Phase 1C — local React user interface (2026-12-10)

The user interface is a local React/TypeScript single-page application. Each page queries the existing FastAPI application-data API through Vite's loopback-only proxy and displays returned data. It has no scientific mock fallback. TanStack Query handles request caching, cancellation, one bounded transient retry and loading/error/empty states. Dates and forecast combinations are selected only from API availability rows. Grid values join to the authoritative static geometry by `grid_id`; missing values remain no-data. The default map is offline and does not request a basemap; OpenStreetMap is an optional, explicitly toggled network layer.

The six routes cover overview, validation forecast, accepted vegetation observations, model analytics, historical satellite summaries, and exact saved-model replay. Validation actuals and errors are labeled retrospective. Historical summaries keep acquisition support visible and do not interpolate satellite gaps. The AI Prediction Lab first obtains a single validation record using the exact optional sample filters (region, model, horizon, target, grid, record ID), previews the existing 13 forecast-time predictors without target/error fields, then sends one record/model pair to archived inference. The output is compared with the archived prediction only to check reproducibility, not forecast skill. Analytics-only baselines remain unavailable to inference.

The sample route filters are additive and backward-compatible. They are constrained to the existing validation feature/prediction artifacts; responses state the validation partition and `test_used=false`. A dedicated integration test guards exact record lookup. All changes are to application/backend code and documentation; no satellite/weather data, final model, training set, validation model artifact or held-out test artifact changed.

Frontend verification used strict TypeScript build, focused Biome lint, 11 frontend unit tests, full project pytest (90 passed), browser route inspection and one explicit real Ridge inference replay. The service already bound on port 8000 was left untouched; Phase 1C launched the current workspace API at 127.0.0.1:8001 and set the Vite development proxy accordingly.

## Application Phase 2 — frozen heat-risk threshold calibration

The Phase 2 historical reference cutoff is the frozen split manifest's earliest validation issue, 2026-01-22T05:18:33.033Z. Before validation prediction rows or classifications were examined, eligible historical Landsat LST was restricted to quality-passed finite observations with both acquisition time and product-generation-plus-24-hour estimated availability strictly before this cutoff. Duplicate grid/acquisition rows are median-collapsed. Seasons use Asia/Kolkata target-acquisition month and are shared study-area-wide.

Each acquisition receives equal total weight; each eligible grid observation in it receives 1 divided by that acquisition's observation count. P50/P90 use the weighted inverse empirical CDF (smallest observed temperature whose cumulative weight reaches q times total weight). Minimum support is five acquisitions, 100 unique grids, and 500 collapsed grid-acquisition observations; these are engineering safeguards. DJF calibrated to P50 18.8519°C and P90 24.7212°C (40 acquisitions, 2,400 grids, 55,091 observations); MAM 35.0807°C and 42.8132°C (36, 2,400, 66,389); SON 26.1133°C and 32.9403°C (29, 2,400, 46,135). JJA has only four acquisitions and is unavailable; its categories must return no_data. Thresholds and source hashes are frozen in `data/app/heat_risk_v1/`; full definitions and limitations are in `docs/application/HEAT_RISK_METHODOLOGY.md`.

## Heat-risk classification methodology

The Phase 2 heat-risk classifier uses existing archived LST forecasts as its prediction stage. A deterministic backend then compares full-precision predicted temperature with historical, acquisition-balanced seasonal thresholds. Calibration is limited to quality-passed annual Landsat observations acquired and estimated available before the earliest frozen validation issue (`2026-01-22T05:18:33.033Z`). Product availability uses generation time plus the project's 24-hour allowance as an estimate, not a measured publication timestamp. Shared Asia/Kolkata seasonal references use weighted inverse empirical CDF P50/P90. At least 5 acquisitions, 100 grids and 500 grid-acquisition rows are required; JJA has 4 acquisitions and is unavailable. Thresholds were frozen before classification validation. Categories are low below P50, moderate from P50 to below P90, and high at or above P90; unsupported, invalid or missing cases are no_data. See `docs/application/HEAT_RISK_METHODOLOGY.md` and `data/app/heat_risk_v1/classification_manifest.json`.
