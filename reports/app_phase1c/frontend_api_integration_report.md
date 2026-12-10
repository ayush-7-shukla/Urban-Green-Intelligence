# Frontend API integration report — Phase 1C

The frontend uses the typed fetch wrapper in `frontend/src/api/client.ts` and endpoint methods in `frontend/src/api/endpoints.ts`. Requests are same-origin `/api/v1` requests through Vite's local-only proxy. Queries are keyed by their actual filters, use abort signals, have a 20-second timeout and one bounded retry for transient errors. Mutations do not retry automatically.

The UI pages use the implemented project, geometry, forecast availability/map/summary/grid details, vegetation availability/map, historical summary, model comparison/phase/horizon/region/acquisition/feature/CV, validation-sample and archived-inference endpoints. Values join to original grid polygons by `grid_id`. The frontend does not call Earth Engine, Open-Meteo, or model training code.

## Compatibility enhancement

`GET /api/v1/models/predictions/sample` now accepts optional exact selection filters for region, model, horizon, target timestamp, grid and record ID. It returns at most the requested existing validation row and records filter values in response metadata. No client-provided path or partition selector is accepted. Existing calls with the original `limit`, `region`, and `model_id` parameters remain valid. The sample is from the approved validation archive (`partition=validation`, `test_used=false`).

## Integrity and trust boundaries

- Existing prediction IDs, geometry, model artifacts, feature transformation, targets and splits are unchanged.
- The model request contains the opaque validation `record_id` and an allowlisted trained model identifier; the server retrieves predictors from fixed local records.
- Target LST and signed error are not shown as inference features. They are visible only as clearly labeled retrospective evaluation context in other screens.
- Filter options come from API availability results. Empty/missing values remain empty/no-data.
- Service runs on loopback at 8001 for this session because 8000 was already occupied by an unidentified older service. No unidentified process was terminated.
