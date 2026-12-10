# Viva explanation: relative surface heat-risk classification

## What problem does this solve?

The regression system predicts daytime Landsat land-surface temperature. The application now converts that continuous output to three interpretable relative categories using seasonal historical references. It is not a human heat-health model.

## Why two stages?

The regression model estimates temperature from forecast-time features. The deterministic category step is then just a comparison with a frozen reference. This avoids training another classifier on labels that were generated from the same temperature thresholds.

## Why seasonal thresholds?

The surface-temperature distribution differs strongly across Dehradun seasons. Comparing a target with one all-year threshold would conflate seasonal background conditions. The same four-season reference is shared across regions and forecasting methods so map categories are comparable.

## How are thresholds protected from leakage?

The cutoff is the earliest archived validation issue. Historical records must have both acquisition and estimated availability before that point. Availability is estimated from product-generation time plus 24 hours. Weights make each acquisition contribute equal total mass. Thresholds were calibrated and checkpointed before any validation categories or accuracy metrics were calculated.

## Why is summer unavailable?

Only four distinct JJA acquisitions passed the historical eligibility filters. The frozen engineering safeguard requires five, so the system publishes no JJA thresholds and returns `no_data`. Relaxing the rule after seeing validation would weaken the precommitted methodology.

## What do the validation metrics mean?

Accuracy and class metrics compare categories from archived predicted and observed LST using identical fixed thresholds. XGBoost had the strongest balanced accuracy and macro F1 in this seven-acquisition validation archive, while its high-category recall (0.7578) differed from other methods. These data are repeated spatial cells and three horizons over seven temporal targets, so they are preliminary descriptive evidence, not independent millions of forecasts or final test performance.

## What are the main limitations?

The thresholds describe historical surface temperatures and depend on clear-sky satellite sampling. One season lacks minimum support. Validation spans only seven target acquisitions. Human exposure, humidity at people, indoor conditions and health outcomes are outside the dataset. The interface therefore labels this relative surface heat risk and avoids saying that a low category is medically safe.
