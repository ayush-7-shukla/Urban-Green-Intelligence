# Pre-training readiness report

Status: dataset preparation checks are complete; manual review and explicit approval are still required. No ML model was trained or evaluated.

- Primary data: 147,706 rows, 15 candidate predictors, one target.
- Original 13-predictor baseline preserved.
- Missing required values: 0; duplicate keys: 0; invalid range/logical values: 0; leakage violations: 0.
- Independent target acquisitions: 35, with only one summer acquisition; test is a chronological holdout and was not used for feature-target EDA.
- Split boundary note: under estimated Landsat generation +24 h, validation-label clearance to the earliest test issue is 1 h 23 min 49 s; it passes but is narrow, and actual Earth Engine publication time is not exposed per image. Revisit if the availability buffer changes.
- Limitations: archived exact ECMWF run coverage begins in 2024; satellite clear-sky acquisition cadence is sparse; availability timestamps are conservative estimates; spatial weather values repeat across nearby cells; the dataset does not establish predictive accuracy.

Automated tests: 26 passed, 0 failed. Export checks: 44 manifest-listed files verified with no checksum/row/schema errors.

Review the 20-row sample, 100-row sample, validation and split reports, and manifest before authorizing training.
