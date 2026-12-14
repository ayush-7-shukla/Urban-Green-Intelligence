# Urban Green Intelligence: Windows Team Setup

This guide runs the current application from the GitHub feature branch and runtime files tracked in `runtime_package/`. The bundled ZIP supplies prepared application data, heat-risk thresholds and classifications, archived validation examples, and saved Phase 2 inference models. It does not contain the reserved `UGI_Test` partition.

## Requirements

- Windows 10 or 11, PowerShell 5.1 or PowerShell 7, Git, and Python/Node versions listed below.
- Python 3.12 (the saved-model environment was built with Python 3.12.5).
- Node.js 20.19+, 22.12+, or 24+ and npm (these are the Vite engine ranges recorded in the package lock; `npm ci` installs the exact locked frontend tree).
- About 1 GB of free space for the source checkout, Python environment, Node dependencies, and extracted runtime data.

The frontend runs at `http://127.0.0.1:5173`; the local API runs at `http://127.0.0.1:8001`. No Earth Engine login is needed for the read-only dashboard and archived inference. Do not start a Cloudflare tunnel for ordinary local use. GitHub currently reports this destination repository as public, so anyone can clone the code and download its runtime package.

Some older recovery and backend notes in `docs/application/` contain absolute `E:\` paths from the original owner's laptop. Those are historical local references, not application dependencies; use this guide's relative paths on another computer.

## 1. Clone the application

Open PowerShell in the directory where you want the project, then run:

```powershell
git clone --branch feature/heat-risk-minimal-ui --single-branch https://github.com/ayush-7-shukla/Urban-Green-Intelligence.git
Set-Location .\Urban-Green-Intelligence
```

The repository is currently public, so clone does not require GitHub authentication. If its visibility changes later and Git prompts for authentication, use Git Credential Manager or the GitHub browser sign-in flow. Never paste a token into a command or project file.

From the cloned project root, run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\setup_windows.ps1
.\scripts\start_app.ps1
```

Setup automatically locates the single ZIP in `runtime_package/`, validates its SHA-256 sidecar and artifact manifest, rejects unlisted or unsafe archive paths, then extracts the runtime data idempotently. It creates `.venv`, installs the pinned Python dependencies from `requirements.lock`, and runs `npm ci` in `frontend`.

If PowerShell reports a file was downloaded from another computer and blocked, use `Unblock-File` on the setup script and run it again. The process-scoped execution policy above does not change the laptop's permanent policy.

The frontend opens at `http://127.0.0.1:5173`. The API readiness endpoint is `http://127.0.0.1:8001/api/v1/ready`; API docs are at `http://127.0.0.1:8001/docs`. The application includes heat-risk maps, archived forecast maps, vegetation monitoring, historical trends, and model/research analytics. Archived inference uses saved models and archived validation inputs only; setup does not train models or evaluate held-out test rows.

## Run from VS Code

Open the cloned folder with **File → Open Folder** in VS Code. Use **Terminal → New Terminal**, then run the setup and start commands above. For manual debugging, open two terminals:

```powershell
# Terminal 1: backend
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

```powershell
# Terminal 2: frontend
Set-Location .\frontend
npm run dev
```

Open `http://127.0.0.1:5173`. Stop each manual server with `Ctrl+C` in its terminal.

## Troubleshooting

- **Repository clone fails:** verify network access and the GitHub repository URL; do not copy credentials into the repository.
- **ZIP checksum differs:** stop and request a clean copy of both the ZIP and its checksum sidecar.
- **Runtime manifest/hash check fails:** re-extract the original ZIP; do not edit threshold, classification, or model files to silence the check.
- **Python or model load errors:** use Python 3.12 and reinstall with `\.venv\Scripts\python.exe -m pip install -r requirements.lock`. The models are versioned artifacts and are not retrained during setup.
- **`npm ci` fails:** install Node.js 20.19+, 22.12+, or 24+, open a new terminal so PATH refreshes, then rerun `npm ci` from `frontend`.
- **Port 8001 or 5173 is occupied:** close the other application using that port, then rerun the start script. The script does not terminate unrelated processes.
- **API is live but not ready:** check that the runtime ZIP was extracted into the repository root and that `data/app/v1/APP_DATA_MANIFEST.json`, `data/app/heat_risk_v1`, `models/ml_phase2_v1`, and `reports/heat_risk_v1` are present. Review backend output in the backend window.
- **Map tiles do not appear:** map geometry and values come from the local API; the optional basemap requires an internet connection.
- **Archived inference is unavailable:** verify the model hashes against `models/ml_phase2_v1/model_manifest.json` and ensure Python dependencies were installed from the lockfile.

## Data scope and safe handling

The runtime ZIP contains only prepared application data, heat-risk runtime/evaluation summaries, selected Phase 2 metadata and model binaries. It excludes source training matrices, raw/interim/final datasets, `UGI_Test`, virtual environments, `node_modules`, caches, credentials, logs, and Cloudflare tunnel settings. The repository is currently public; do not add private or personal data to it.
