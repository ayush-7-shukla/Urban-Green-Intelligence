# Frontend QA report — Phase 1C

Date: 2026-12-10. Local-only checks; data source is the existing verified API and application package.

| Area | Observed result |
|---|---|
| Overview `/` | Backend-ready state, six region catalog entries, 2,400 grid cells, actual method metrics and dataset counts rendered. Offline geometry map loaded. |
| Forecast `/forecast` | Recommended Clement Town/Ridge/24 h exact timestamps returned 400/400. Region changed to FRI; real support changed to 384/400 and 96.0% with 16 no-data cells. Layer CSV download completed. |
| Vegetation `/vegetation` | Accepted FRI date list and current 2026-05-23 record loaded. NDVI was 370/400 (92.5%); index selector changed to NDBI and updated the summary/map. |
| Models `/models` | Six methods, correct validation cohort (20,078 rows per method; seven acquisitions; test_used false), metric sorting/table, phase comparison, horizon and region summaries, feature importance and saved temporal CV loaded. |
| Historical `/historical` | Yearly LST loaded with acquisition counts and spatial coverage. Selectors changed to monthly NDWI; API returned 98 periods / 441 contributing acquisitions. |
| Prediction Lab `/prediction-lab` | Exact record and 13 forecast-time features appeared. Explicit Ridge replay returned 36.778479 °C and 0.00000000 °C difference from stored result. Test partition remained marked not accessed. |
| Responsive layout | Overview visually inspected at 390×844 mobile viewport and desktop pages at 1366×768. Mobile hero spacing was adjusted to keep its archive badge clear of the heading. |
| Browser console | No error-level console entries during the inspected flows. |
| Frontend unit suite | 11 passed across 3 files. |
| Backend/project suite | 90 passed; one upstream deprecation warning only. |
| Typecheck and bundle | Strict TypeScript + Vite production build passed. |
| Lint and package audit | Focused Biome lint passed; npm reports 0 vulnerabilities. |

Browser screenshots were reviewed inline but not saved as project PNGs; the browser interface used for this QA did not provide a direct workspace file export path.

## Manual screenshot capture

QA screenshots were captured and reviewed inline during browser verification, but the browser tool did not expose a supported path to write those image bytes into the workspace. No screenshot PNGs are claimed as deliverables. For saved screenshots, use the manual steps in `reports/figures/app_phase1c/README.md` while both local services are running.
