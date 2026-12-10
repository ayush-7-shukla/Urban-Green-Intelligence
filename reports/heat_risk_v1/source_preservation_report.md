# Source preservation and integrity report

The byte-level audit `python -m backend.audit_integrity` passed **128/128 SHA-256 checks** across the Phase 1A app manifest, final scientific dataset manifest, and saved Phase 2 model manifest.

The audit opens manifest metadata and streams file bytes into SHA-256; it never parses scientific data rows. Files identified as locked-test artifacts were checked by byte hash only. No test target, predictor, distribution, score, or prediction was loaded or calculated.

No raw satellite or weather data, frozen train/validation/test split, existing regression prediction, saved model binary, or authoritative geometry was modified. The two frozen heat-risk artifacts and their validation-only derived classification output are new permitted artifacts under `data/app/heat_risk_v1/`. The research confusion figure is a derived evaluation output; the frontend includes a copy for local display.

Audit details: `reports/app_phase1b/source_integrity_audit.json`. The preserved Phase 1 backup was previously verified by the user as 3,493/3,493 files with size and SHA-256; this phase made no changes to that backup.
