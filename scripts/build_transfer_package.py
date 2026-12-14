"""Build a manifest-checked handoff ZIP from explicit application runtime artifacts."""
from __future__ import annotations

import hashlib
import json
import shutil
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP_ROOT = ROOT / "data/app/v1"
APP_MANIFEST = APP_ROOT / "APP_DATA_MANIFEST.json"
RUNTIME_MANIFEST = "data/app/TRANSFER_ARTIFACT_MANIFEST.json"

HEAT_RISK = [
    "data/app/heat_risk_v1/archived_validation_classifications.parquet",
    "data/app/heat_risk_v1/classification_manifest.json",
    "data/app/heat_risk_v1/seasonal_thresholds.csv",
    "data/app/heat_risk_v1/seasonal_thresholds.json",
]
HEAT_REPORTS = [
    "reports/heat_risk_v1/classification_confusion_matrices.csv",
    "reports/heat_risk_v1/classification_evaluation_manifest.json",
    "reports/heat_risk_v1/classification_metrics.csv",
    "reports/heat_risk_v1/classification_metrics_acquisition_balanced.csv",
    "reports/heat_risk_v1/classification_metrics_by_acquisition.csv",
    "reports/heat_risk_v1/classification_metrics_by_horizon.csv",
    "reports/heat_risk_v1/classification_metrics_by_region.csv",
]
PHASE2 = [
    "models/ml_phase2_v1/feature_allowlist.json",
    "models/ml_phase2_v1/feature_importance.csv",
    "models/ml_phase2_v1/linear_regression.joblib",
    "models/ml_phase2_v1/model_manifest.json",
    "models/ml_phase2_v1/model_registry.json",
    "models/ml_phase2_v1/random_forest.joblib",
    "models/ml_phase2_v1/ridge_regression.joblib",
    "models/ml_phase2_v1/selected_configurations.json",
    "models/ml_phase2_v1/training_configuration.yaml",
    "models/ml_phase2_v1/xgboost.joblib",
    "models/ml_phase2_v1/xgboost.json",
]
HANDOFF = [
    "TEAM_SETUP_GUIDE.md",
    "requirements.lock",
    "scripts/setup_windows.ps1",
    "scripts/start_app.ps1",
]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    app_manifest = json.loads(APP_MANIFEST.read_text(encoding="utf-8"))
    if app_manifest.get("test_isolation") is None:
        raise SystemExit("Application manifest is missing its test-isolation statement.")
    paths = ["data/app/v1/APP_DATA_MANIFEST.json"]
    paths.extend(f"data/app/v1/{entry['relative_path']}" for entry in app_manifest["artifacts"])
    paths.extend(HEAT_RISK + HEAT_REPORTS + PHASE2 + HANDOFF)
    paths = list(dict.fromkeys(paths))

    forbidden = ("UGI_Test", "test_partition", "data/final/", "data/raw/", "data/interim/", "data/processed/", "data/predictions/", "models/ml_phase1_v1/")
    for name in paths:
        lowered = name.lower()
        if any(token.lower() in lowered for token in forbidden):
            raise SystemExit(f"Forbidden/reserved path selected for handoff: {name}")
        if any(secret in lowered for secret in ("credential", "token", "secret", ".env", ".pem", ".key")):
            raise SystemExit(f"Potential secret path selected for handoff: {name}")

    # Validate every manifest-listed app artifact against its stored checksum before packaging.
    for entry in app_manifest["artifacts"]:
        path = APP_ROOT / entry["relative_path"]
        if not path.is_file() or path.stat().st_size != entry["file_size_bytes"] or sha256(path) != entry["sha256"]:
            raise SystemExit(f"APP_DATA_MANIFEST integrity check failed: {entry['relative_path']}")

    records = []
    for name in paths:
        path = ROOT / name
        if not path.is_file():
            raise SystemExit(f"Required runtime/handoff file is missing: {name}")
        records.append({"path": name.replace("\\", "/"), "size_bytes": path.stat().st_size, "sha256": sha256(path)})

    stamp = time.strftime("%Y%m%d_%H%M%S")
    output_dir = ROOT / "transfer_packages" / f"ugi_runtime_{stamp}"
    suffix = 1
    while output_dir.exists():
        output_dir = ROOT / "transfer_packages" / f"ugi_runtime_{stamp}_{suffix}"
        suffix += 1
    staging = output_dir / "staging"
    staging.mkdir(parents=True)

    manifest = {
        "package_id": output_dir.name,
        "created_at_local": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "purpose": "Windows runtime handoff; source code comes from the private GitHub branch.",
        "app_data_manifest_sha256": sha256(APP_MANIFEST),
        "artifact_count": len(records),
        "artifacts": records,
        "excluded": [
            "reserved UGI_Test and held-out test partition files",
            "raw/interim/processed/final/prediction source datasets and training matrices",
            "Phase 1 model binaries and model cross-validation reference tables",
            "credentials, tokens, environment secrets, personal configuration, Cloudflare settings",
            "virtual environments, node_modules, caches, logs, and temporary files",
        ],
    }
    manifest_path = staging / RUNTIME_MANIFEST
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    manifest_sidecar = output_dir / "runtime_artifact_manifest.json"
    shutil.copy2(manifest_path, manifest_sidecar)

    for name in paths:
        target = staging / Path(name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, target)

    zip_path = output_dir / f"ugi_runtime_artifacts_{stamp}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        for path in sorted(staging.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(staging).as_posix())
    archive_hash = sha256(zip_path)
    sidecar = zip_path.with_suffix(zip_path.suffix + ".sha256")
    sidecar.write_text(f"{archive_hash} *{zip_path.name}\n", encoding="ascii")

    extracted_bytes = sum(item["size_bytes"] for item in records) + manifest_path.stat().st_size
    shutil.rmtree(staging)
    print(json.dumps({
        "package_dir": str(output_dir),
        "zip": str(zip_path),
        "zip_size_bytes": zip_path.stat().st_size,
        "zip_sha256": archive_hash,
        "manifest": str(manifest_sidecar),
        "manifest_artifact_count": len(records),
        "zip_entry_count_including_manifest": len(records) + 1,
        "uncompressed_payload_bytes_including_manifest": extracted_bytes,
    }, indent=2))


if __name__ == "__main__":
    main()
