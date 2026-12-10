"""Sequential Earth Engine table exports with SQLite checkpoints and Drive retrieval."""
from __future__ import annotations

import hashlib
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import ee
import pandas as pd
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from io import FileIO


class ExportManager:
    """Submit one export at a time, resume by task ID, and verify downloaded CSVs."""

    def __init__(self, database: str | Path = "checkpoints/exports.sqlite", output_dir: str | Path = "data/raw"):
        self.database = Path(database)
        self.database.parent.mkdir(parents=True, exist_ok=True)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.database) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS batches (
                batch_id TEXT PRIMARY KEY, dataset TEXT NOT NULL, start_date TEXT, end_date TEXT,
                task_id TEXT, drive_prefix TEXT, status TEXT NOT NULL, retry_count INTEGER NOT NULL DEFAULT 0,
                output_path TEXT, expected_record_count INTEGER, record_count INTEGER,
                validation_status TEXT, output_sha256 TEXT,
                error_message TEXT, updated_at TEXT NOT NULL
            )""")

    def _record(self, batch_id: str, **values: object) -> None:
        values["updated_at"] = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self.database) as db:
            existing = db.execute("SELECT batch_id FROM batches WHERE batch_id=?", (batch_id,)).fetchone()
            if existing:
                assignments = ",".join(f"{key}=?" for key in values)
                db.execute(f"UPDATE batches SET {assignments} WHERE batch_id=?", (*values.values(), batch_id))
            else:
                fields = {"batch_id": batch_id, **values}
                db.execute(f"INSERT INTO batches ({','.join(fields)}) VALUES ({','.join('?' for _ in fields)})", tuple(fields.values()))

    def status(self, batch_id: str) -> dict | None:
        with sqlite3.connect(self.database) as db:
            db.row_factory = sqlite3.Row
            row = db.execute("SELECT * FROM batches WHERE batch_id=?", (batch_id,)).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _drive_service():
        credentials = ee.data.get_persistent_credentials()
        return build("drive", "v3", credentials=credentials, cache_discovery=False)

    def _download_drive_files(self, prefix: str, target: Path) -> list[Path]:
        service = self._drive_service()
        files, token = [], None
        while True:
            response = service.files().list(
                q=f"name contains '{prefix}' and mimeType != 'application/vnd.google-apps.folder' and trashed=false",
                fields="nextPageToken,files(id,name,mimeType,modifiedTime,size)", pageSize=1000,
                pageToken=token,
            ).execute()
            files.extend(item for item in response.get("files", []) if item["name"].startswith(prefix))
            token = response.get("nextPageToken")
            if not token:
                break
        if not files:
            raise FileNotFoundError(f"Earth Engine task completed but Drive export {prefix!r} was not found")
        paths = []
        for item in files:
            path = target if len(files) == 1 else target.with_name(f"{target.stem}_{item['name'][-8:]}.csv")
            request = service.files().get_media(fileId=item["id"])
            with FileIO(path, "wb") as handle:
                downloader = MediaIoBaseDownload(handle, request)
                done = False
                while not done:
                    _, done = downloader.next_chunk()
            paths.append(path)
        return paths

    def run_table_batch(self, *, batch_id: str, dataset: str, start_date: str, end_date: str,
                        collection: ee.FeatureCollection, selectors: list[str],
                        required_columns: list[str], drive_folder: str = "Urban_Green_Intelligence",
                        max_retries: int = 3, poll_seconds: int = 30,
                        expected_record_count: int | None = None) -> Path:
        row = self.status(batch_id)
        if row and row["status"] == "verified" and row["output_path"]:
            output = Path(row["output_path"])
            if output.exists() and self._sha256(output) == row["output_sha256"]:
                return output

        # retry_count is an audit total across resumptions. Bound retries for
        # each invocation independently so a prior exhausted run does not make
        # a corrected batch permanently un-runnable.
        attempts = row["retry_count"] if row else 0
        attempts_this_run = 0
        last_error = row["error_message"] if row else None
        while attempts_this_run <= max_retries:
            task_id = None
            try:
                task_id = row["task_id"] if row and row["status"] in {"running", "completed"} else None
                if task_id:
                    prefix = row.get("drive_prefix") or f"ugi_{dataset}_{batch_id}"
                    status = ee.data.getTaskStatus(task_id)[0]
                else:
                    description = f"ugi_{dataset}_{batch_id}_r{attempts}"[:100]
                    prefix = description
                    self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                                 drive_prefix=prefix, status="pending", retry_count=attempts,
                                 expected_record_count=expected_record_count)
                    task = ee.batch.Export.table.toDrive(
                        collection=collection, description=description, folder=drive_folder,
                        fileNamePrefix=prefix, fileFormat="CSV", selectors=selectors,
                    )
                    task.start()
                    task_id = task.id
                    self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                                 task_id=task_id, drive_prefix=prefix, status="running", retry_count=attempts, error_message=None)
                    status = task.status()

                while status.get("state") in {"READY", "RUNNING"}:
                    self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                                 task_id=task_id, drive_prefix=prefix, status="running", retry_count=attempts)
                    time.sleep(poll_seconds)
                    status = ee.data.getTaskStatus(task_id)[0]

                if status.get("state") != "COMPLETED":
                    raise RuntimeError(status.get("error_message") or f"Export state: {status.get('state')}")
                self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                             task_id=task_id, drive_prefix=prefix, status="completed", retry_count=attempts)

                target = self.output_dir / dataset / f"{batch_id}.csv"
                target.parent.mkdir(parents=True, exist_ok=True)
                downloaded = self._download_drive_files(prefix, target)
                frames = [pd.read_csv(path, dtype={"grid_id": "string"}) for path in downloaded]
                combined = pd.concat(frames, ignore_index=True)
                missing = set(required_columns) - set(combined.columns)
                if missing:
                    raise ValueError(f"Downloaded batch missing columns: {sorted(missing)}")
                if len(downloaded) > 1:
                    combined.to_csv(target, index=False)
                if expected_record_count is not None and len(combined) != expected_record_count:
                    raise ValueError(f"Expected {expected_record_count} records, received {len(combined)}")
                digest = self._sha256(target)
                self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                             task_id=task_id, drive_prefix=prefix, status="verified", retry_count=attempts,
                             output_path=str(target), record_count=len(combined),
                             expected_record_count=expected_record_count,
                             validation_status="passed", output_sha256=digest, error_message=None)
                return target
            except Exception as exc:
                last_error = str(exc)
                attempts += 1
                attempts_this_run += 1
                current = self.status(batch_id)
                if current and current["status"] == "completed" and current.get("task_id"):
                    # Preserve the completed task ID and retry only local Drive retrieval/validation.
                    self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                                 task_id=current["task_id"], drive_prefix=current.get("drive_prefix"),
                                 status="completed", retry_count=attempts,
                                 expected_record_count=expected_record_count, error_message=last_error)
                    row = self.status(batch_id)
                else:
                    self._record(batch_id, dataset=dataset, start_date=start_date, end_date=end_date,
                                 task_id=None, status="failed", retry_count=attempts,
                                 expected_record_count=expected_record_count, error_message=last_error)
                    row = None
                if attempts_this_run > max_retries:
                    break
                time.sleep(min(2 ** (attempts - 1), 60))
        raise RuntimeError(f"Batch {batch_id} failed after {attempts} attempts: {last_error}")

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
