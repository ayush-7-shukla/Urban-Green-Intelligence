# ML Phase 1 viva explanation

## What was predicted?

The target is future Landsat land-surface temperature in degrees Celsius for a grid cell.

## What models were compared?

Persistence and issue-time-safe historical climatology are reference baselines. Linear Regression provides a simple linear benchmark; Random Forest and XGBoost model nonlinear relationships.

## How was leakage controlled?

The chronological train partition was used for fitting and training-only scaling. The validation partition was used for model comparison. The held-out test partition was not used for predictions or evaluation. The feature list excludes record identifiers and coordinates; the precipitation candidate was constant and the lead candidate exactly duplicated horizon plus a constant.

## What do the metrics mean?

MAE is average absolute error in °C; RMSE gives larger errors more influence; R² compares residual variance with target variance; bias is mean predicted minus actual temperature. Acquisition-balanced MAE gives each target acquisition equal weight. Skill is computed on a shared validation cohort against each baseline.

## What is the main result?

The lowest common-cohort validation MAE in this initial comparison belongs to **historical_climatology** (1.676 °C). This is a preliminary validation result, not a test estimate or evidence of generalization to unseen periods.

## What are key limitations?

There are seven validation acquisitions; data are spatially clustered and validation periods may differ from training. Satellite observation ages and clear-sky availability can shape the sample. Importance and coefficient values are not causal. No hyperparameter tuning was performed.

## What happens next?

Review the pilot/model quality report and decide whether a separately scoped next phase is appropriate. Test evaluation is not part of this completed phase.
