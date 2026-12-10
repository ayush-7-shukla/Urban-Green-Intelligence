# API endpoint inventory

Methods and paths below are extracted from the running application OpenAPI document. All listed endpoints were registered; individual integration coverage is reported in `backend_test_report.md`.

| Method | Endpoint | Purpose | Status |
|---|---|---|---|
| GET | `/health` | Server liveness | Implemented |
| GET | `/api/v1/regions` | Available study regions | Implemented |
| GET | `/api/v1/health` | API liveness | Implemented |
| GET | `/api/v1/ready` | Application data readiness | Implemented |
| GET | `/api/v1/project/summary` | Dashboard overview | Implemented |
| GET | `/api/v1/project/metadata` | Application metadata and limitations | Implemented |
| GET | `/api/v1/project/regions` | Available study regions | Implemented |
| GET | `/api/v1/geometry/regions` | Authoritative study-region GeoJSON | Implemented |
| GET | `/api/v1/geometry/grids` | Authoritative grid polygons | Implemented |
| GET | `/api/v1/geometry/grids/{grid_id}` | One authoritative grid cell | Implemented |
| GET | `/api/v1/forecasts/availability` | Observed archived forecast combinations | Implemented |
| GET | `/api/v1/forecasts/map` | Archived forecast map values | Implemented |
| GET | `/api/v1/forecasts/summary` | Statistics for selected archived forecast | Implemented |
| GET | `/api/v1/forecasts/grid/{grid_id}` | Archived forecast and input details for one grid cell | Implemented |
| GET | `/api/v1/vegetation/availability` | Availability | Implemented |
| GET | `/api/v1/vegetation/map` | Vegetation Map | Implemented |
| GET | `/api/v1/vegetation/summary` | Vegetation Summary | Implemented |
| GET | `/api/v1/historical/lst` | Historical Lst | Implemented |
| GET | `/api/v1/historical/vegetation` | Historical Vegetation | Implemented |
| GET | `/api/v1/models` | Registry | Implemented |
| GET | `/api/v1/models/comparison` | Comparison | Implemented |
| GET | `/api/v1/models/{model_id}/metrics` | Model Metrics | Implemented |
| GET | `/api/v1/models/phase-comparison` | Phase Comparison | Implemented |
| GET | `/api/v1/models/region-metrics` | Region Metrics | Implemented |
| GET | `/api/v1/models/horizon-metrics` | Horizon Metrics | Implemented |
| GET | `/api/v1/models/acquisition-metrics` | Acquisition Metrics | Implemented |
| GET | `/api/v1/models/temporal-cv` | Temporal Cv | Implemented |
| GET | `/api/v1/models/feature-importance` | Feature Importance | Implemented |
| GET | `/api/v1/models/hyperparameters` | Hyperparameters | Implemented |
| GET | `/api/v1/models/predictions/sample` | Predictions Sample | Implemented |
| POST | `/api/v1/inference/archived` | Archived Inference | Implemented |

### Phase 1C compatibility note

`GET /api/v1/models/predictions/sample` also accepts optional `horizon_hours`, `target_acquisition_time_utc`, `grid_id`, and `record_id` filters. Combined with region/model this supports exact saved validation-row handoff from the frontend Prediction Lab. Existing unfiltered behavior is retained. See `docs/application/API_CONTRACT.md` and `reports/app_phase1c/api_integration_report.md`.
