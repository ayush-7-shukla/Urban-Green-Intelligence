# Phase 2 environment

- Interpreter: `E:\ugi major project\.venv\Scripts\python.exe` (3.12.5).
- Project venv: PASS.
- `pip check`: PASS (no broken requirements).
- Packages: `{"earthengine-api": "1.7.56", "joblib": "1.6.0", "matplotlib": "3.11.2", "numpy": "2.5.5", "pandas": "3.1.2", "pyarrow": "24.0.0", "pytest": "8.4.2", "scikit-learn": "1.10.0", "xgboost": "3.4.1"}`.
- Hardware at start: `{"cpu_logical": 12, "ram_total_gb": 7.710807800292969, "ram_available_gb": 0.7563209533691406, "ram_load_percent": 90, "worker_limit": 1}`.
- Execution: CPU only; one worker, sequential family/candidate/fold execution.
- The earlier protobuf conflicts were observed only in the unrelated global Python environment; no global package changes are part of this Phase 2 run.
