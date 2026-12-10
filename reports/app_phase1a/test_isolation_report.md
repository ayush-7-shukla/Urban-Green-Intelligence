# Test isolation report

- No locked test Parquet/CSV rows, target values or test predictions were opened.
- A date-only row from `data/final/splits/UGI_Split_Manifest.csv` was used to set an exclusive cutoff of **2026-05-25T00:00:00+00:00**, the start of the UTC date of the first test target.
- Application LST and vegetation observation outputs stop before that cutoff. Forecast application exports contain only the Phase 2 validation cohort (20,078 records × six methods).
- Source hashes are retained for train/validation, processed history, Phase 1/2 model and prediction artifacts; post-run values are verified. No original data/model was modified.
