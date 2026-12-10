# Frontend user guide — Phase 1C

## Run the app

Use `frontend/README.md` for install and startup. On this workstation run FastAPI at `127.0.0.1:8001` and Vite at `127.0.0.1:5173`. The UI reads only the existing application API. No Earth Engine, weather API or training command is called from the browser.

## Explore the six pages

1. **Overview** — review the six Dehradun regions, 2,400 authoritative cells, saved validation comparison and dataset counts. Select a region or open its forecast.
2. **LST Forecasting** — choose only an advertised region/model/horizon/target/issue combination. Use predicted, retrospective observed or retrospective signed-error layers; inspect an available polygon for cell-level context. Export only the selected returned layer.
3. **Vegetation Monitoring** — choose a study region, an accepted observation date and NDVI/NDBI/NDWI. Coverage and missing cells describe accepted observations for that acquisition.
4. **AI Model Analytics** — compare six methods using the metric selector and table. Review horizon/region performance, bounded scatter sample, model-specific importance and saved temporal CV. Validation uses seven acquisitions; it is not operational generalization.
5. **Historical Analysis** — select region, variable, aggregation and years. Acquisition/month/year/season rows preserve actual satellite support and do not interpolate gaps.
6. **AI Prediction Lab** — select a real validation record and trained model. Review the read-only 13 forecast-time inputs, then run one archived inference. It reports its real result and agreement with stored output; it is not a live forecast and does not evaluate test data.

## Read the science labels

LST is daytime clear-sky land-surface temperature, not air temperature or a validated health-risk score. Spectral indices are unitless proxies, not direct ground measurements or canopy percentages. Missing cells are no-data, not zero. Forecast actual/error layers are retrospective. The locked test partition remains unaccessed.

## Troubleshooting

If the header says the backend is unavailable, start the local API command in `frontend/README.md`, confirm `/api/v1/ready`, then reload. Query failures have a retry control. Empty-state messages mean the selected combination has no matching accepted/archived rows.
