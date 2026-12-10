# Local dashboard demonstration walkthrough

The demonstration is read-only except for one explicit saved-model replay. It uses archived validation and accepted satellite records, not live forecasts.

1. Open Overview and point out six regions, 2,400 permanent 100 m grid cells and the offline region map.
2. Open Clement Town forecast and retain the recommended 24-hour Ridge selection: issue `2026-05-16 05:17:34.218 UTC`, target `2026-05-17 05:17:34.218 UTC`. It contains 400/400 grid cells. Show predicted LST first; then describe observed LST and error as retrospective outcomes.
3. Inspect a cell and follow the saved-record link to Prediction Lab. Review the model inputs, click **Run archived inference**, and confirm the reported saved output agrees within `1e-5 °C`.
4. Open Vegetation Monitoring and review accepted FRI NDVI for `2026-05-23`: 370/400 cells (92.5%). Change index to NDBI or NDWI to show a distinct observed variable; do not infer percent vegetation cover.
5. Open Historical Analysis and explain that annual values equally weight acquisition summaries; gaps remain visible because satellites do not measure every day.
6. Open Model Analytics. Explain that climatology is the best overall method on the seven-acquisition validation cohort, while XGBoost has the lowest row-level MAE among trained ML models. State the limited validation support and locked test status.

## Expected example checks

- Forecast: mean prediction about `40.7934 °C`; range about `36.6152–43.7989 °C`; mean observed `41.8527 °C`; selected-slice MAE `1.5033 °C`; 100% grid coverage.
- Cell `G100_2105_33510`, Ridge/24 h: archived prediction `36.778479 °C`; archived observation `34.061475 °C`; saved Ridge replay returns `36.778479 °C` (difference `0.00000000 °C`).
- Validation comparison: climatology MAE `1.676 °C`; XGBoost `2.455 °C`; this does not establish generalization outside the saved validation dates.

The dashboard explicitly identifies LST as surface temperature and model results as archived validation. No test metrics, predictions or labels are part of the demonstration.

## Suggested timing (about 7½ minutes)

- Overview and actual Dehradun regions — 45 seconds.
- Archived Clement Town forecast and map layers — 1 minute 30 seconds.
- Inspect a grid cell and run its saved-model replay — 1 minute 30 seconds.
- Vegetation indices and accepted observation date — 1 minute.
- Historical acquisition support and visible gaps — 45 seconds.
- Validation metrics and Phase 1 versus Phase 2 comparison — 1 minute 30 seconds.
- Scientific limits, future work and approval gate — 30 seconds.
