# Heat-risk integration and test report

## Automated checks

- Full Python suite: **106 passed, 0 failed**. One upstream Starlette/httpx deprecation warning from the installed test-client dependency.
- Heat-risk API/calibration/classifier focused suite: **16 passed**; the full suite includes those tests.
- Frontend Vitest: **11 passed** across 3 files.
- TypeScript strict build and Vite production build: **passed**.
- Biome lint for `frontend/src`: **30 files checked, no diagnostics**.
- Live source backend readiness at `127.0.0.1:8001`: **ready**; Vite development frontend at `127.0.0.1:5173` connected through its configured `/api` and `/health` proxy.

## Browser workflows

Reviewed in the in-app browser at desktop (1366×768) and narrow mobile (390×844) sizes:

- Overview loaded with the archive summary and all six selectable regions.
- Heat Risk Forecast loaded Clement Town / Ridge / 24 h / 17 May 2026; the API supplied 400/400 cells and categories 0 low, 391 moderate, 9 high. The sum reconciled to 400.
- Selected-grid details returned the same backend class and frozen seasonal P50/P90 as the mapped cell. Predicted LST and retrospective observed-category layers both switched successfully; all category layers use backend results.
- Vegetation Monitoring loaded the accepted FRI 23 May 2026 NDVI observation (370/400 cells, 92.5% coverage) with local offline geometry.
- Historical Trends loaded nine yearly LST summary periods for Clement Town, with actual support and no interpolation.
- Research & Analytics rendered seasonal thresholds, six-method overall and acquisition-balanced metrics, and the selectable XGBoost confusion matrix.
- The saved Ridge model replay completed on an approved validation record: predicted 36.78°C, stored prediction 36.78°C, delta 0.00000000°C. The UI explicitly excluded observed target/error inputs and marked test as not accessed.
- Browser console error query returned an empty list. The optional basemap stayed off; no tile service was needed.

## Limitations

Validation comprises seven independent target acquisitions, repeated over locations and forecast horizons. It remains descriptive validation and does not establish final test or operational forecast performance. JJA thresholds and classifications are unavailable under the frozen support gate.

## Port and startup configuration

The backend default (`UGI_PORT`), `scripts/start_backend.ps1`, and the Vite `/api` and `/health` proxy consistently use `127.0.0.1:8001`; frontend dev uses `127.0.0.1:5173`. A previous unrelated listener on port 8000 was left untouched. The documented startup script does not require administrator privileges.
