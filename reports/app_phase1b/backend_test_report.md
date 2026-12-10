# Backend test report

The complete existing project suite plus backend integrations passed: **89 passed, 0 failed, 0 skipped**. This preserves the prior 82 passing tests and adds seven actual-artifact backend integration tests. One existing documentation assertion was updated because the contract moved from specification-only to implemented /api/v1 routes. Coverage includes readiness, geometry counts, exact forecast selection and coverage, actual vegetation/historical/model artifacts, error status, archived replay for all four trained models and OpenAPI. Test execution: `.venv\Scripts\python.exe -m pytest -q`.

Live Uvicorn smoke: passed at localhost port 8000. `/health`, `/api/v1/ready`, `/docs`, `/openapi.json`, overview, regions geometry, Clement Town geometry, forecast availability, vegetation availability, historical yearly LST, and model comparison returned HTTP 200. A live exact-timestamp forecast summary also returned HTTP 200 with 400/400 coverage.

`pip check`: no broken requirements. `compileall backend`: passed. TestClient emits a Starlette deprecation warning about its compatibility adapter; requests currently pass.
