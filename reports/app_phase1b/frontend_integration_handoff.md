# Frontend integration handoff

Use base URL `http://127.0.0.1:8000/api/v1`. Fetch `/forecasts/availability` before map/summary requests and pass the returned exact timezone-aware UTC issue and target values. Fetch GeoJSON once and join separate value responses using `grid_id`. Values are Celsius or unitless spectral index as named; elevation is metres, radiation W/m², rain mm. No-data remains absent/null and is accompanied by coverage. Errors follow `{status:"error",error:{code,message,details?}}`.

Actual successful payloads and OpenAPI are in `data/demo/backend_v1/`. Start at `/project/summary`, select six-region geometry, load forecast controls from observed availability, then show grid detail. Label archived validation and retrospective outcomes in the UI. No frontend code is included in this phase.
