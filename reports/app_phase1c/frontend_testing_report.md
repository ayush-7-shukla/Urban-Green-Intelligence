# Frontend testing report

## Automated checks

- `npm run lint`: passed; Biome checked 28 TypeScript/TSX/CSS source files for unused imports and unreachable code.
- `npm test`: 3 test files, 11 tests passed. Tests cover timestamp query encoding and API failures, grid-ID joins and colour ranges including missing/constant/negative values, and loading/error/empty states.
- `npm run build`: passed; `tsc -b` strict TypeScript check and Vite 8 production build both succeeded.
- `.venv\Scripts\python.exe -m pytest -q`: 90 passed, 0 failed, one upstream Starlette/httpx deprecation warning.

## Real browser/API checks

All six routes loaded from the running Vite app and actual FastAPI API. Verified Clement Town 400/400 and FRI 384/400 forecast coverage, Predicted/Observed/Error layer selection, canvas polygon click and real feature/target detail, exact Forecast-to-Lab record handoff, Ridge replay with zero displayed difference, vegetation index/date changes, historical frequency/variable changes, model metric selection, direct nested-route reload, mobile layout, offline map state, CSV download, and no console errors.

No synthetic science fixture was used in browser testing. Unit-level tests use deterministic fixtures only for utility/component isolation.
