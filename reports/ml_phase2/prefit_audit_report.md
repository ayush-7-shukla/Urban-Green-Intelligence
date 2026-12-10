# Phase 2 pre-fit audit

## Input and integrity checks

- Dataset version: 1.0.0; all 44 manifest-listed files passed streaming SHA-256 checks.
- Train/validation rows: 94,829/20,078; acquisitions: 21/7.
- Required development features and labels have no null or infinite values; record IDs and forecasting keys are unique; horizons and issue-to-target intervals match 24/48/72 hours.
- Train/validation target-acquisition groups are disjoint and chronological. The external boundary has 148.76 hours of label-availability clearance under the primary +24 h assumption.
- Label-only clearance sensitivity: {"24h": 148.7572313888889, "48h": 124.7572313888889, "72h": 100.7572313888889} hours at 24/48/72 h. Stricter values are not full predictor-availability reconstructions.
- Test lock: PASS. Test files were only streamed for manifest SHA-256; no test rows, feature values, target values or distributions were parsed. No test prediction or evaluation code path exists.
- Phase 1 feature audits reconfirmed: selected-time precipitation all zero; forecast lead exactly horizon+11. The Phase 1 F13 allowlist is preserved.
- Start resources: `{"cpu_logical": 12, "ram_total_gb": 7.710807800292969, "ram_available_gb": 0.7563209533691406, "ram_load_percent": 90, "worker_limit": 1}`.

## Rolling-origin folds

Boundaries follow the requested acquisition-index windows, with whole acquisitions retained and then availability-purged if needed. Training labels must have estimated availability no later than the earliest issue time in each validation block.

fold_id  training_rows  validation_rows purged_acquisitions  purged_rows  temporal_clearance_hours  leakage_check_pass
 fold_1          41732            23682                                0                448.875119                True
 fold_2          65414            10752                                0                829.242357                True
 fold_3          76166            18663                                0                 34.416210                True

Detailed UTC acquisition lists and clearance times are in `temporal_fold_manifest.csv`. Fold 3 is the tightest at 34.42 hours under the primary assumption. The 48/72-hour fold sensitivity subtracts the additional label delay only; predictors are not reconstructed.
