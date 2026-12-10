# Urban Green Intelligence: database + ML pipeline

PostGIS schema and the machine-learning pipeline for the Dehradun vegetation / heat-risk project.
The ML pipeline and database were tested end to end (pipeline -> PostgreSQL 16 + PostGIS 3.4) on **synthetic**
data. The Earth Engine download scripts were tested **offline only** (with faked Earth Engine replies); the dataset
names and band scalings were checked against the current Earth Engine catalog, but the first real run is yours:
use `--test`. See "Read this first".

```
database/schema.sql      PostgreSQL/PostGIS schema (tables, enums, indexes, API views). Re-runnable.
ml/config.py             every tunable number (years, label quantiles, features, thresholds, weights)
ml/synthetic_data.py     fake Dehradun-like data so you can run everything before GEE export is ready
ml/features.py           loading, validation, label derivation, feature engineering
ml/models.py             Random Forest / XGBoost / soft-voting ensemble, search spaces, metrics
ml/train.py              tuning, model comparison, honest evaluation, final model, plots
ml/analysis.py           NDVI-LST regression, change detection, anomaly alerts, recommendation engine
ml/run_pipeline.py       runs everything -> outputs/
ml/predict.py            score a new year with the saved model
ml/load_to_db.py         load outputs into PostGIS (one transaction)
gee/gee_export.py        download NDVI, LST, land cover, terrain, population from Google Earth Engine
gee/osm_roads.py         road density from OpenStreetMap
gee/build_dataset.py     merge both into data/readings.csv (what the ML pipeline reads)
gee/test_offline.py      tests for the download scripts that need no Earth Engine account
backend/                 Node.js + Express REST API over the database (see backend/README.md); 29 tests
dashboard/               React + Leaflet website that reads the API (see dashboard/README.md)
database/api_role.sql    least-privilege database user for the API
examples/synthetic_run/  report plot + metrics from a synthetic run
```

## Read this first

**Every number below comes from synthetic data. They prove the code works; they say nothing about Dehradun.**
Real accuracy depends on the real GEE export. Expect different numbers, and treat them as the result.

## Step 1: get the real data (Google Earth Engine)

Use the **Google Cloud project ID** that is registered for Earth Engine (e.g. `my-project-123`), not your e-mail.

```bash
pip install -r gee/requirements-gee.txt
earthengine authenticate                                   # once; opens a browser
python gee/test_offline.py                                 # optional: checks the scripts, no account needed

python gee/gee_export.py --project YOUR_PROJECT_ID --test  # 20 zones, 1 year. CHECK THE NUMBERS FIRST
python gee/gee_export.py --project YOUR_PROJECT_ID         # full run: 1,600 zones x 7 years (resumable)
python gee/osm_roads.py                                    # road density from OpenStreetMap
python gee/build_dataset.py                                # -> data/readings.csv

cd ml && python run_pipeline.py                            # real run (no --synthetic)
```

What `--test` should show for central Dehradun in the pre-monsoon season: NDVI roughly 0.15 to 0.60, LST roughly
30 to 45 C, land-cover shares adding up to about 100, `valid_pixel_pct` mostly above 60. If LST looks like 300
(Kelvin) or NDVI is outside -1 to 1, stop and tell me.

If a full run times out, lower `--chunk` (e.g. 100) or `--workers`. Each finished request is cached in
`data/_gee_cache/`, so re-running continues where it stopped. Edit the settings at the top of `gee_export.py`
(area, zone size, season, years, cloud limits). To keep only zones inside the municipal boundary, pass
`--boundary your_boundary.geojson`.

Sources used: Sentinel-2 SR Harmonized (NDVI, cloud-masked with SCL), Landsat 8 + 9 Collection 2 Level-2
(surface temperature), Dynamic World (land-cover shares), SRTM (elevation, slope), WorldPop 100 m (population),
OpenStreetMap (roads).

Honest limits of these inputs: Landsat passes at about 10:30 local time, so LST is morning surface temperature, not
the afternoon peak. Earth Engine's WorldPop stops at 2020, so population is held at its 2020 value for later years,
and roads are one current OpenStreetMap snapshot for all years. Dust and haze can survive cloud masking in
April-June.

## Step 2: serve it (the API)

After `load_to_db.py`, start the API (full guide: `backend/README.md`):

```bash
psql urban_green -v api_password='choose-a-strong-password' -f database/api_role.sql
cd backend && npm install && cp .env.example .env     # edit DATABASE_URL and ADMIN_API_KEY
npm start                                             # http://localhost:4000/api
npm test
```

## Step 3: open the dashboard

```bash
cd dashboard && npm install && cp .env.example .env     # VITE_API_URL = your API address
npm run dev                                             # http://localhost:5173  (API must be running)
```
The dashboard has not been compiled or run by the author yet: run `npm run build` first and report any error.

## Quick start (synthetic data, no Earth Engine needed)

```bash
pip install -r requirements.txt
createdb urban_green
psql urban_green -f database/schema.sql

cd ml
python run_pipeline.py --synthetic        # ~15 min on 1 CPU core, much faster on a multi-core laptop
python run_pipeline.py --synthetic --fast # ~4 min, tiny search; for debugging only
export DATABASE_URL=postgresql://user:password@localhost:5432/urban_green
python load_to_db.py
python predict.py --year 2025             # score a year with the saved model
```

`schema.sql` needs the PostGIS extension available on the server (`CREATE EXTENSION postgis` is in the file).

## Data contract: what the Earth Engine export produces

The scripts above write these two files into `data/` for you. If you make them another way, they must look like this.

**`data/zones.geojson`**: one Polygon per zone (a 500 m grid or wards), EPSG:4326, properties:
`zone_code` (unique string), `ward_name` (optional), `elevation_m`, `slope_deg`.

**`data/readings.csv`**: one row per zone x year.

| column | meaning | source |
|---|---|---|
| `zone_code`, `year` | keys | |
| `ndvi_mean`, `ndvi_std` | NDVI mean / std inside the zone | Sentinel-2 SR, cloud-masked, same-season median composite |
| `lst_mean_c` | land surface temperature, **degrees Celsius** | Landsat 8/9 Collection 2 Level 2, band ST_B10 |
| `veg_pct`, `built_up_pct`, `open_land_pct`, `water_pct` | land-cover shares of the zone (%), should sum to ~100 | Dynamic World class fractions (trees/grass/crops/shrub -> veg; built; bare -> open; water) |
| `road_density_km_km2` | road length / zone area | OpenStreetMap |
| `pop_density_per_km2` | people per km2 | WorldPop |
| `valid_pixel_pct` | % of the zone with clear (cloud-free) observations | from the cloud mask |

Use the **same season every year** (for Dehradun, pre-monsoon April-June is the natural choice) so years are
comparable. The loader assumes Apr 1 - Jun 30 unless you provide `data/periods.csv` (`year,start_date,end_date`).
`features.validate()` stops the run with a clear message on the usual export mistakes (Kelvin instead of
Celsius, un-scaled NDVI, duplicate rows, unknown zones).

## How the pipeline avoids misleading results

1. **No label leakage.** The heat-risk class is derived from LST, so *current-year LST is not a feature*.
   The synopsis lists LST as an input; including it would give ~100% accuracy that means nothing. Last year's
   LST rank *is* used (legitimate "predict from history"), and the `surface_only` set uses no LST at all.
2. **Spatial cross-validation.** Neighbouring zones look alike, so random splits flatter the model.
   Tuning uses 4 km spatial blocks that are never split between train and validation.
3. **Untouched future year.** The latest labelled year is never used for tuning or model selection.
   The winner is picked by cross-validation, not by its holdout score.
4. **Baselines.** "Majority class" and "persistence" (assume last year's class repeats). If the ML doesn't beat
   persistence on your data, say so in the report.
5. **Stability.** Leave-one-year-out F1 shows the year-to-year spread, so you can report a range, not one lucky number.
6. **Ordinal-aware metrics.** Besides accuracy / precision / recall / F1 (as in the synopsis), quadratic kappa and
   "within one class" are reported, because calling a Very High zone "Low" is worse than calling it "High".

## Results on the synthetic data (code validation only)

Selected by spatial CV: **XGBoost on `surface_plus_history`** (24 features, 4 classes, ~7,850 training rows).

| | macro-F1 | accuracy |
|---|---|---|
| Baseline: majority class | 0.11 | 0.29 |
| Baseline: persistence | 0.64 | 0.62 |
| Spatial CV (training years) | 0.75 | n/a |
| **Holdout 2025 (never tuned on)** | **0.67** | **0.65** |
| Leave-one-year-out, mean (range) | 0.72 (0.67 to 0.75) | |

On the holdout year: precision 0.66, recall 0.67, quadratic kappa 0.80, 98% of zones within one class,
Very High recall 0.86. Most errors are Low <-> Medium at the quantile boundary, which is inherent to binning a
continuous temperature. All six candidates (RF / XGBoost / ensemble x two feature sets) land within 0.017 F1
of each other on the holdout, so don't read much into which one "wins"; that is within noise.
The `surface_only` models (no LST history at all) also beat persistence here.

Other analyses (synthetic): cross-sectional NDVI-LST slope -2.2 C per +0.1 NDVI; converting open land to
vegetation cools by about 0.85 C per 10 percentage points (95% CI -1.05 to -0.71; the true value built into the
synthetic data is -1.0); anomaly detection found 25 of 28 injected clearing events with 0 false alarms
(the injected events are large, so real data will be harder).

## Design decisions you should know about

- **Labels are relative.** Low/Medium/High/Very High = a zone's LST rank among all zones *in that year*
  (default 25/30/30/15%). This makes the task about *where* is hot, robust to hot or cool summers. The side effect:
  "number of Very High zones" is constant every year by definition, so trend charts must use absolute values
  (`v_city_period_summary` gives average / 90th-percentile LST and zones >= 40 C). Change `RISK_QUANTILES` or
  switch to absolute thresholds in `features.add_labels` if your supervisor prefers.
- **Additions beyond the synopsis**: elevation and slope (terrain strongly affects LST; it was the top feature),
  open-land share (needed for plantation suitability), and neighbour-zone features (heat spills over).
- **Anomaly rule**: adjusted NDVI drop >= 0.10 AND robust z <= -3 AND >= 10 percentage points of vegetation cover lost
  (an independent land-cover signal must agree) AND the zone had vegetation to lose. Output is a *lead to verify on the
  ground* (`status` workflow in the DB), never proof of illegal felling. Calibrate thresholds against a few
  sites you verify on high-resolution imagery.
- **Recommendation score** = 0.40 heat + 0.25 population + 0.20 open-land suitability + 0.15 estimated cooling
  (weights in `config.REC_WEIGHTS`; the components are stored separately so the dashboard can explain each rank).
  `est_cooling_c` is an *indicative* estimate from an observational regression, not a guaranteed outcome.
- **NDVI fixed-effects slope is attenuated** (-0.37 vs -2.2 cross-sectional) because year-to-year NDVI noise
  dilutes it. Report both and explain; use the land-cover regression for planting effect.

## Database map

`cities` > `zones` (PostGIS polygons) | `periods` | `environmental_readings` (zone x period; ML input) |
`change_detection` | `model_runs` + `feature_importances` | `heat_risk_predictions` | `anomalies` (review workflow) |
`recommendations` | `regression_results`.
Views for the API: `v_zone_map_latest` (one row per zone, with geometry: your Leaflet layer),
`v_zone_period` (any year; the one the API uses), `v_zone_timeseries`, `v_city_period_summary`, `v_latest_period`.
Example: `SELECT jsonb_build_object('type','Feature','geometry',ST_AsGeoJSON(geom)::jsonb,'properties',to_jsonb(v)-'geom') FROM v_zone_map_latest v;`

## Known limitations

- Predictions for the first year are absent when using the history model (it needs a previous year); the observed
  class is still stored in `environmental_readings.observed_risk`.
- Dashboard "predictions" for past years are out-of-fold (a model that did not see that zone's block) but did see
  other blocks of the same year, so they are slightly optimistic. The holdout-year and leave-one-year-out numbers
  are the conservative ones to quote.
- With 1,600 zones x 7 years the data is small. Finer zones or more years would help the models.
