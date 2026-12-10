# Frontend feature inventory

| Route | Implemented features | API sources |
|---|---|---|
| `/` Overview | Real summary cards; six-region clickable geometry; region selection and direct Forecast/Vegetation links; six-method MAE chart; historical accepted observation totals; readiness indicator. | `/project/summary`, `/project/regions`, `/geometry/regions`, `/models/comparison`, `/historical/lst`, `/health`, `/api/v1/ready` |
| `/forecast` | Advertised region/model/horizon/date choices; exact issue/target selection; predicted, retrospective observed and signed-error layers; 400-cell geometry; coverage/no-data; grid detail panel; layer CSV; link exact record to Lab. | `/forecasts/availability`, `/forecasts/map`, `/forecasts/summary`, `/forecasts/grid/{grid_id}` |
| `/vegetation` | Accepted date and NDVI/NDBI/NDWI controls; cell map; value/coverage/quality panel; index histogram; CSV. | `/vegetation/availability`, `/vegetation/map`, `/vegetation/summary`, geometry endpoint |
| `/models` | Six-method comparisons; metric selector/sorting/export; Phase1/Phase2; region/horizon; actual-vs-predicted sample; model-specific feature importance; temporal-CV results and limitations. | `/models`, `/models/comparison`, `/models/phase-comparison`, `/models/region-metrics`, `/models/horizon-metrics`, `/models/acquisition-metrics`, `/models/predictions/sample`, `/models/feature-importance`, `/models/temporal-cv` |
| `/historical` | Region/variable/frequency/year filters; acquisition/month/year/season summaries; charts, tables, acquisition support, coverage and CSV. | `/historical/lst`, `/historical/vegetation` |
| `/prediction-lab` | Exact validation record selection; read-only 13-feature preview; explicit trained-model replay; returned prediction and archive difference; excluded target/test indicator. | `/forecasts/availability`, `/forecasts/map`, `/forecasts/grid/{grid_id}`, `/models/predictions/sample`, `POST /inference/archived` |

Shared across routes: direct route refresh, data source context, loading/error/empty states, query retry, local cached geometry, responsive navigation, scientific caveats and accessible labels for controls. No live forecast, new satellite/weather collection or model training action exists in the UI.
