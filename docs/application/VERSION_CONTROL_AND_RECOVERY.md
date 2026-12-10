# Version control and recovery

This document describes the local source checkpoint and the complete recovery copy. Large scientific datasets, trained model binaries, local databases, caches and dependencies are deliberately not part of the Git source commit; they are preserved in the timestamped `E:\ugi_backups\ugi_major_project_full_20261210_215115` backup with a SHA-256 manifest. The backup includes `.git` history after the release checkpoint, all frozen data/model files and authoritative application geometry. `.venv`, `node_modules`, `frontend/dist`, and regenerable caches are excluded and are reinstalled or rebuilt.

## Inspect Git

From `E:\ugi major project`:

```powershell
git status --short --branch
git log --oneline --decorate --all
git show --stat v1.0-full-dashboard
git branch --list
git tag --list
git remote -v
```

The initial release checkpoint is `v1.0-full-dashboard` on `backup/full-dashboard-v1`. The working feature branch is `feature/heat-risk-minimal-ui`. No remote is configured; no repository has been created and nothing has been pushed.

To inspect the preserved release without changing the active branch:

```powershell
git show v1.0-full-dashboard:README.md
git worktree add "E:\ugi_backups\dashboard-v1-inspection" v1.0-full-dashboard
```

Remove the inspection worktree only after confirming it contains no new work:

```powershell
git worktree remove "E:\ugi_backups\dashboard-v1-inspection"
```

## Recover a branch without discarding new work

First save any uncommitted work on a separate branch or copy it elsewhere. Do not use `git reset --hard`, `git clean -fd`, or force-push as a recovery shortcut. To make a new branch from the frozen tag:

```powershell
git switch -c recovery/inspect-dashboard-v1 v1.0-full-dashboard
```

To restore the committed source version into a separate folder, use a new worktree path as above. Existing uncommitted files in the primary checkout remain untouched.

## Restore local scientific files

Find the exact backup directory under `E:\ugi_backups\` and inspect `BACKUP_MANIFEST.json`. Restore the full project to a new empty destination first; do not overlay a working checkout until its local changes have been separately saved:

```powershell
$backup = "E:\ugi_backups\ugi_major_project_full_20261210_215115"
$restore = "E:\ugi major project recovery"
New-Item -ItemType Directory -Path $restore
Copy-Item -LiteralPath $backup -Destination $restore -Recurse
```

The resulting layout is `$restore\ugi_major_project_full_20261210_215115`. For a clean recovery checkout, clone/checkout the Git source separately, then copy the excluded `data\raw`, `data\interim`, `data\processed`, `data\final`, `data\predictions`, `checkpoints`, `models`, and required `data\app` files from the verified backup into that checkout. Compare restored files against manifest sizes/hashes before use. This project contains a held-out test partition; preserve its files as-is and do not inspect their rows or targets outside an explicitly approved evaluation.

## Reinstall dependencies

In the restored source directory:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
cd frontend
npm ci
```

The pre-existing `.venv`, `frontend\node_modules` and `frontend\dist` were excluded because they are regenerable and platform-specific.

## Start the application

In separate PowerShell terminals (the frontend proxy currently targets port 8001):

```powershell
cd "E:\ugi major project"
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
```

```powershell
cd "E:\ugi major project\frontend"
npm run dev
```

Open `http://127.0.0.1:5173/`. The verified release uses only local application data. The optional OpenStreetMap layer is the only map layer requiring network access.

## Verify a backup

`BACKUP_MANIFEST.json` contains each copied relative path, byte size and SHA-256 digest. Recompute hashes before restoring or moving the backup; compare both file sizes and digests. The report never includes credential values. Authentication files outside the project were not copied.
