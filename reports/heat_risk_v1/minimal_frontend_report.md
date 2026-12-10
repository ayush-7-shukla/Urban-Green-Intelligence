# Minimal frontend implementation report

## Navigation and hierarchy

Primary navigation now contains Overview, Heat Risk Forecast, Vegetation Monitoring, and Historical Trends. Research & Analytics groups regression evaluation, heat-risk evaluation, archived LST details, and the saved-model AI Prediction Lab. Previous `/forecast`, `/models`, and `/prediction-lab` paths redirect to their corresponding research tabs.

## Heat-risk forecast

The default page emphasizes region, forecast horizon, available acquisition, category layer, count cards, and a large interactive map. Method selection, cell features, thresholds, observed evaluation values, and category explanation are disclosed only when expanded. Categories are received from the backend; browser code does not calculate thresholds or categories. Map geometry remains authoritative and joins by permanent grid ID. Predicted LST, retrospective observed categories/temperature, and retrospective error are separate layers.

## Overview and companion pages

Overview presents an archived heat-risk example, study-area selector/map and a concise FRI vegetation snapshot. Vegetation Monitoring defaults to NDVI, retains all existing index/region/date choices and selected-cell details, and places histogram and index explanation behind progressive disclosures. Historical Trends retains its variable/region/date/aggregation controls and time-series chart while moving detailed row/season support into an expandable panel. No missing time periods are interpolated.

## Preservation

The existing model comparison, Phase 1/2 comparison, horizon/region views, feature importance, actual-vs-predicted chart, temporal CV diagnostics, archived forecast detail, and actual saved-model inference remain available under Research & Analytics. The confusion-matrix figure and selectable 3×3 backend count matrix are available in Heat Risk Evaluation. Offline polygon maps remain default; optional OpenStreetMap is user-triggered.

## Browser review

At the 1366×768 desktop viewport the Clement Town 24-hour archived example renders its map and controls. At 390×844 the controls and count cards stack into two columns and the map remains scroll-accessible without horizontal page overflow. The initial result is 400/400, with 0 low, 391 moderate, and 9 high. No browser console errors were recorded during the reviewed flows.
