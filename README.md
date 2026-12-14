# Urban Green Intelligence

A reproducible, quality-controlled data pipeline for vegetation monitoring and clear-sky daytime Landsat land surface temperature analysis in six Dehradun study regions. Historical collection, final dataset preparation, ML Phase 1 and ML Phase 2 direct-model optimization are complete. Phase 2 used train-only rolling-origin selection and external validation; the held-out test partition remains locked and unevaluated.

## Run the application on Windows

```powershell
git clone --branch feature/heat-risk-minimal-ui --single-branch https://github.com/ayush-7-shukla/Urban-Green-Intelligence.git
Set-Location .\Urban-Green-Intelligence
.\scripts\setup_windows.ps1
.\scripts\start_app.ps1
```

Setup extracts the checksummed runtime package already bundled in `runtime_package/`, installs the Python lockfile and frontend dependencies, and verifies artifact hashes. The dashboard opens at `http://127.0.0.1:5173`. See [TEAM_SETUP_GUIDE.md](TEAM_SETUP_GUIDE.md) for requirements and troubleshooting. The destination repository is currently public.

## Environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

`requirements.lock` records the exact package versions resolved in the current environment. Install it with `pip install -r requirements.lock` for a matching environment.

## Earth Engine authentication

In PowerShell at the project directory, run:

```powershell
.\.venv\Scripts\python.exe main.py --authenticate
```

Complete Google OAuth in the browser opened by the official Earth Engine client. Do not share authorization codes, tokens or passwords in chat or store them here. After sign-in, verify the account is registered for Earth Engine and has read access to both configured assets. The pipeline does not enable billing or paid services.

## Commands

```powershell
.\.venv\Scripts\python.exe main.py --weather-feasibility
.\.venv\Scripts\python.exe main.py --collect-weather
.\.venv\Scripts\python.exe main.py --verify-assets
.\.venv\Scripts\python.exe main.py --check-sentinel2-reference
.\.venv\Scripts\python.exe main.py --collect-satellite-pilot
.\.venv\Scripts\python.exe main.py --collect-elevation
.\.venv\Scripts\python.exe main.py --clean-pilot-sources
.\.venv\Scripts\python.exe main.py --integrate-pilot
.\.venv\Scripts\python.exe main.py --run-pilot
.\.venv\Scripts\python.exe main.py --status
.\.venv\Scripts\python.exe main.py --collect-full-history-satellites
.\.venv\Scripts\python.exe main.py --collect-full-history-weather
.\.venv\Scripts\python.exe main.py --clean-full-history-satellites
.\.venv\Scripts\python.exe main.py --integrate-full-history
.\.venv\Scripts\python.exe main.py --finalize-full-history-reports
```

`--run-pilot` runs pilot stages only. Historical collection commands reuse verified checkpoints, monitor exports, retry bounded failures and preserve outputs locally. The default config uses the approved 60-day prior-LST maximum; `config/config_previous_lst_32d.yaml` preserves the reproducible 32-day baseline. ML Phase 1 and Phase 2 are complete; see `reports/ml_phase2/ml_phase2_completion_report.md` and the Phase 2 monthly summary. The local FastAPI backend and React Phase 1C dashboard are implemented; see `reports/app_phase1b/` and `reports/app_phase1c/`.

## Data and reports

- Raw source files: `data/raw/`
- Processed tables: `data/processed/`
- Export checkpoints: `checkpoints/exports.sqlite`
- Quality reports and plots: `reports/`
- Run logs: `logs/`

Source satellite tables keep pre-pilot lookback dates. Raw data is retained separately from cleaned observations and rejected records. Weather API data is attributed to Open-Meteo and retains model-grid coordinates and source times.

## Current status

See `PROGRESS.md`, [`reports/pilot_audit_report.md`](reports/pilot_audit_report.md) and `reports/full_collection_report.md` for collection history. Final ML-ready preparation and the approved initial model comparison are complete. Any test-set evaluation, tuning or additional modeling needs a separately approved phase.

## Application Phase 1B — local API

Start the read-only backend with `.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001`. Swagger is at `http://127.0.0.1:8001/docs`; readiness is `/api/v1/ready`. Reports are in `reports/app_phase1b/` and `reports/app_phase1c/`, and actual endpoint samples are in `data/demo/backend_v1/`. React Phase 1C is complete; use `frontend/README.md` and `docs/application/FRONTEND_USER_GUIDE.md`.



## Final pre-training dataset package

Rebuild final exports from saved processed Parquet, without recollection:

```powershell
.\.venv\Scripts\python.exe -m src.final_dataset_preparation
```

Start dataset review with `data/final/samples/UGI_Sample_20_Rows_With_Metadata.csv`, then read `reports/manual_dataset_verification_guide.md`. The model candidate matrix is `data/final/forecasting/UGI_ML_Ready_15_Features.csv`; it includes a non-predictor `record_id` for traceability. Phase 1's effective 13-feature allowlist is stored in `models/ml_phase1_v1/feature_allowlist.json`.

Key reports: `reports/final_dataset_preparation_report.md`, `reports/feature_schema_audit.md`, `reports/eda_report.md`, `reports/final_temporal_leakage_report.md`, `reports/ml_split_report.md`, `reports/final_dataset_validation_report.md`, `reports/pre_training_readiness_report.md`, and `reports/ml_phase1/ml_phase1_completion_report.md`. Beginner-friendly viva notes: `reports/viva_dataset_preparation_explanation.md` and `reports/ml_phase1/viva_ml_phase1_explanation.md`.


## ML Phase 2 direct-model optimization

Reproduce the train-only rolling-origin search, frozen final fits, external validation, reports and offline demo exports with:

```powershell
.\.venv\Scripts\python.exe -m src.ml.run_ml_phase2
```

The search resumes completed fold experiments from `reports/ml_phase2/`. It never reads test values. Current validation results identify historical climatology as the strongest overall method and Ridge Regression as the internally selected experimental ML method; see the completion report for all metrics and limitations. Five explanation notebooks are under `notebooks/10_*.ipynb` through `notebooks/14_*.ipynb`; they load saved outputs and do not retrain expensive models.


## Application Development Phase 1A — data foundation status

Application Phase 1A data preparation and local geometry acceptance are complete. The app catalog, 120,468 archived validation rows, six authoritative geometry datasets, exact availability matrix, cutoff-safe historical summaries, model metadata, API/frontend specifications and checksummed manifest are under `data/app/v1/`, `docs/application/` and `reports/app_phase1a/`. All GeoJSONs were validated against the catalog and predictions. The API remains a specification; no backend or frontend is implemented.

Application Phase 1A data preparation, Phase 1B FastAPI and Phase 1C React frontend are complete. Phase 1D is not authorized by this implementation and remains gated on user review.


## Version control and recovery

The local source checkpoint, private-remote setup status, and restore procedure are documented in [VERSION_CONTROL_AND_RECOVERY.md](docs/application/VERSION_CONTROL_AND_RECOVERY.md). A full timestamped recovery copy with SHA-256 manifest is stored outside this project under E:\ugi_backups\ugi_major_project_full_20261210_215115.
