# Backend validation report

FastAPI readiness returned `ready`; real local requests returned 200 for liveness/readiness, Swagger, OpenAPI, project summary, six-region geometry, region-specific grid geometry, forecast availability, vegetation availability, historical LST and model comparison. Full live HTTP smoke and actual forecast summary values are recorded in `backend_test_report.md`. Geometry acceptance checks served six region features, 2,400 grid features and exactly 400 Clement Town cells.

Clement Town demonstration: Ridge, 24 h; issue `2026-05-16T05:17:34.218000+00:00`; target `2026-05-17T05:17:34.218000+00:00`; 400/400 cells, 100% coverage. Values are archived validation examples; actuals are retrospective only.
