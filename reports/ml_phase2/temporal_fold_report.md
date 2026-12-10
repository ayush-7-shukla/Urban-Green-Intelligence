# Temporal fold report

Expanding-window folds are grouped by full target acquisition and all horizons. Availability is checked acquisition-wise using the maximum target-label generation+24 h estimate among records in each training acquisition. Folds with ineligible groups purge the entire acquisition. No later acquisition labels enter earlier folds.

fold_id  training_rows  validation_rows purged_acquisitions  purged_rows  temporal_clearance_hours  leakage_check_pass
 fold_1          41732            23682                                0                448.875119                True
 fold_2          65414            10752                                0                829.242357                True
 fold_3          76166            18663                                0                 34.416210                True

The tightest fold clearance is 34.42 h under the approved 24 h estimate. Label-only sensitivity at 48 h and 72 h is respectively 10.42 h and -13.58 h; this does not reconstruct input availability. Fold acquisition dates, purges, latest train label availability and earliest validation issue are recorded in the manifest CSV.
