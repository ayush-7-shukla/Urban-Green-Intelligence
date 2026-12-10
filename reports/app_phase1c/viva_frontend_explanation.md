# Viva preparation — React frontend

## What does the frontend do?

It is a local browser interface for exploring already prepared satellite observations and saved validation forecasts. It asks the local FastAPI service for data and then draws maps, tables and charts. It does not recollect data or train models.

## Why use a permanent grid ID?

The study has six authoritative regions and 2,400 persistent 100 m cells. Geometry and scientific values are separate API responses, so joining on `grid_id` prevents ordering differences from assigning a value to the wrong polygon.

## How are missing observations represented?

Missing cells stay no-data. The map uses a neutral style and cards report available/expected cells and coverage. A missing value is never converted to 0 °C or zero vegetation index.

## Why call the map “archived validation”?

The displayed combinations are saved predictions paired with later Landsat target observations. Actual LST and errors are retrospective validation outcomes, not future measurements. The records cover seven validation acquisitions, so they do not prove general operational performance.

## What is the Prediction Lab?

It selects one real trained-model validation record, shows its existing forecast-time inputs, and asks the backend to rerun a saved model. A close match to its stored result checks that inference is reproducible. It does not calculate new model skill or read the test split.

## What does the model page conclude?

Historical climatology had the best overall validation MAE. Among trained ML methods XGBoost had the lowest row-level MAE, while Linear Regression had the lower acquisition-balanced MAE. Those conclusions differ because they use different weighting. Validation is limited to seven acquisition dates.

## Why does the page say LST is not air temperature?

Landsat measures clear-sky daytime land-surface temperature. Air temperature and human heat-health risk require other observations and exposure/vulnerability information. The interface avoids overstating what the data measure.

## How are API failures handled?

Queries show loading, retryable error and empty-result states. Requests have cancellation, a 20-second timeout and at most one retry for transient errors. A failed value is not replaced with a plausible-looking placeholder.
