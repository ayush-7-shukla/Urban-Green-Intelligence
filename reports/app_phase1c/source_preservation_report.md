# Source preservation report

- The post-implementation byte checksum audit passed **128/128** manifest checks.
- Final dataset files and Phase 2 model artifacts matched their recorded SHA-256 hashes.
- Locked-test file verification was SHA-256 byte-level only. No test rows, predictors, labels, targets, predictions or metrics were parsed or calculated.
- No source satellite/weather data, authoritative geometry, frozen train/validation/test split, or trained model artifact was changed.
- The API addition only filters existing validation prediction rows. Its browser replay uses a validation record and read-only saved model inference.
- The demo generator rewrote only `data/demo/backend_v1/` response examples/OpenAPI. Frontend build outputs are under `frontend/dist/`.
- No new collection, model training, tuning, test evaluation, database, public deployment or user authentication occurred.

Audit command: `.venv\Scripts\python.exe -m backend.audit_integrity`.
