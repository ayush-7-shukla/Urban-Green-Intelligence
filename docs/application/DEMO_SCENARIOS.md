# Demonstration scenarios and five-minute walkthrough

All forecast examples are **Archived validation forecast demonstration** examples. Choose filters from `/api/v1/forecasts/availability`; actual LST is a retrospective label. No locked test dates/targets are exposed.

## Real coverage-based scenarios

The recommended default uses maximum observed grid coverage among `ridge_regression` (Ridge) 24-hour validation combinations, with recency as tie-break (not prediction accuracy): **Clement Town**, target acquisition **2026-05-17T05:17:34.218000+00:00 UTC** (2026-05-17 Asia/Kolkata), **400/400 cells (100.0%)**. Example grid ID: `G100_2105_33510`.

Other real supported cases, per the generated availability matrix, include comparing Ridge/XGBoost/climatology at this date, switching horizons when that exact combination exists, opening the selected grid inspection sample, reviewing accepted Sentinel-2 observations, and showing the Random Forest Phase 1→2 validation MAE improvement (3.725→2.966°C). The full date/model/horizon/region combinations and counts are in the app CSV/JSON; do not assume absent combinations are available.

## Five-minute walkthrough

1. **0:00–0:40:** Introduce six selected Dehradun study regions, the permanent grid and the clear-sky Landsat LST target.
2. **0:40–1:20:** Show the locally exported authoritative region and grid polygons. Their geometry and catalog joins have passed Phase 1A validation.
3. **1:20–2:15:** Open the recommended Ridge 24 h archived validation map and report its measured coverage; explain gray/no-data cells.
4. **2:15–3:05:** Compare Ridge, XGBoost and historical climatology, noting climatology is still the strongest validation benchmark.
5. **3:05–3:45:** Inspect a grid record and distinguish forecast-time predictors from retrospective actual LST.
6. **3:45–4:25:** Show NDVI/NDBI/NDWI as spectral indices and explain quality coverage and their interpretive limits.
7. **4:25–5:00:** Show fold methodology, limited acquisition count, locked test, and future backend/frontend work.

See `data/app/v1/samples/` for genuine machine-readable verification samples and `reports/figures/app_phase1a/clement_town_ridge_24h_archived_validation.png` for the polygon-linked archived prediction preview.
