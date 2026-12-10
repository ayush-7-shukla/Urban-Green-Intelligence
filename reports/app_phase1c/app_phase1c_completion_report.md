# Application Development Phase 1C — React frontend completion report

**Status: implementation complete, ready for user review.** The six-route local frontend is implemented and integrated with the workspace FastAPI backend. Historical collection and all model artifacts remain unchanged. The held-out test split was not accessed, the models were not retrained, and Phase 1D has not started.

## Delivered

- React 19, TypeScript, Vite 8, Tailwind 4, React Router, TanStack Query, React Leaflet, Recharts and Lucide frontend in `frontend/`.
- Six working routes: overview, LST forecasting, vegetation monitoring, model analytics, historical analysis and AI Prediction Lab.
- Data-backed loading, error, empty and retry states; exact observed combinations; coverage/missingness; responsive layouts; current-layer CSV exports.
- Offline map default, with OpenStreetMap tiles available only after explicit user toggle.
- Real API summaries and validation results; no fabricated scientific values or mock science responses.
- User guide, demo walkthrough, API handoff update, demo examples/OpenAPI, updated research/project records and QA reports.

## Exact-record handoff change

Phase 1C required the Prediction Lab to replay a selected validation row. The prior sample endpoint did not support exact selection by cell, horizon and target date, so `GET /api/v1/models/predictions/sample` now accepts optional `region`, `model_id`, `horizon_hours`, `target_acquisition_time_utc`, `grid_id`, and `record_id` filters. Existing calls remain compatible. An integration regression test checks exact record ID selection. The endpoint remains validation-only and confirms `test_used=false`.

## Example walkthrough checks

- Recommended Clement Town / Ridge / 24 h selection (issue `2026-05-16T05:17:34.218000+00:00`, target `2026-05-17T05:17:34.218000+00:00`) returns 400/400 cells. Mean predicted LST is 40.7934 °C; selected-slice MAE is 1.5033 °C.
- Grid `G100_2105_33510` has archived Ridge prediction 36.778479 °C and observation 34.061475 °C. The browser-run saved Ridge replay returned 36.778479 °C, absolute stored-output difference 0.00000000 °C, and within the service's `1e-5 °C` reproducibility tolerance.
- FRI accepted NDVI on 2026-05-23 returned 370/400 cells (92.5%). Switching the live map to NDBI gave a distinct NDBI range and the same 370-cell support.
- Switching Historical Analysis to monthly NDWI returned 98 periods and 441 contributing acquisitions for Clement Town.
- Changing forecast region to FRI updated the real selection to 384/400 cells (96.0%), with 16 explicit no-data cells.

## Verification

- `npm run lint`: passed on 28 frontend files. Biome is intentionally configured for unused-import and unreachable-code checks; strict TypeScript compilation covers the full typed source.
- `npm test`: 3 files, 11 tests passed.
- `npm run build`: strict `tsc -b` and production Vite bundle passed.
- `.venv\Scripts\python.exe -m pytest -q`: 90 passed, 0 failed, one upstream Starlette/httpx deprecation warning.
- `backend.generate_demo`: completed; the real OpenAPI and endpoint examples now include the backward-compatible sample filters.
- Live browser: all six routes rendered against the current workspace API; model replay succeeded; no browser console errors were recorded. Responsive views were inspected at 1365×768 and 390×844.
- Forecast layer CSV export control produced a local CSV download.
- Dependency audit at frontend install: 0 npm vulnerabilities.

## Run locally

The existing machine listener on port 8000 could not be attributed to a process with available permissions and already served older code that ignored exact sample filters. It was left untouched. Current-source backend is running on `127.0.0.1:8001`; `frontend/vite.config.ts` proxies `/api` and `/health` there. Start commands and route guidance are in `frontend/README.md`.

## Known limits and gates

- This is a local read-only research dashboard, not a hosted or operational forecast service.
- OpenStreetMap tiles require network access; all research layers default to offline rendering.
- Forecast actuals/errors are retrospective validation outcomes. Validation has seven target acquisitions and does not establish broad temporal generalization.
- LST is daytime clear-sky land-surface temperature, not air temperature or a validated heat-health risk score. Spectral indices are unitless proxies.
- Screenshot captures were visually inspected in the QA session but are not saved as PNG files in the workspace.
- Do not start deployment/Phase 1D, full-data changes, training, tuning, or any held-out-test analysis without explicit user approval.

## Required acceptance criteria cross-check

All six application routes render actual API-backed content. Overview and forecast region lists expose direct links to both forecasting and vegetation monitoring for each study area. Clicking a forecast map cell displays its saved grid details and creates an exact record link to the Prediction Lab. Predicted/retrospective-observed/retrospective-error layers switch successfully. Nested route reload remains served by Vite. The selected cell was passed into the lab and its real Ridge inference replay agreed with the stored prediction to displayed precision. No full collection, test evaluation, test rows, model fitting or deployment was performed.
