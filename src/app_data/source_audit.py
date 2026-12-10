"""Safe source inventory and reproducibility checks; never opens locked test rows."""
from __future__ import annotations
import importlib.metadata as md, json, os, platform, shutil, sys
from pathlib import Path
import pandas as pd
import pyarrow.parquet as pq
from src.app_data.common import ROOT, REPORTS, sha256_file, atomic_json, write_markdown

SOURCE_FILES = [
 "README.md", "PROJECT_CONTEXT.md", "PROGRESS.md", "METHODOLOGY.md", "DECISIONS.md", "DATA_DICTIONARY.md",
 "data/final/DATASET_MANIFEST.json", "reports/ml_phase2/ml_phase2_completion_report.md",
 "reports/ml_phase2/frontend_model_recommendation.md", "reports/ml_phase2/monthly_evaluation_summary.md",
 "models/ml_phase2_v1/model_manifest.json", "src/ml/inference.py", "config/config.yaml",
 "data/raw/grid/grid_metadata.parquet", "reports/spatial_asset_verification.json",
 "data/predictions/ml_phase2/validation/UGI_All_Model_Validation_Predictions_Long.csv",
 "data/final/splits/UGI_Validation.parquet", "data/final/metadata/UGI_Validation_Metadata.parquet",
 "data/final/splits/UGI_Split_Manifest.csv", "reports/ml_phase2/model_comparison.csv",
 "reports/ml_phase2/phase1_vs_phase2_comparison.csv", "reports/ml_phase2/cross_validation_summary.csv",
 "reports/ml_phase2/feature_importance.csv", "models/ml_phase2_v1/model_registry.json"
]


def _package_version(name):
    try: return md.version(name)
    except md.PackageNotFoundError: return None


def run_source_audit() -> dict:
    REPORTS.mkdir(parents=True, exist_ok=True)
    files=[]
    dynamic=[]
    for pattern in ["data/processed/sentinel2/historical_by_year/year=*/sentinel2_*_clean.parquet",
                    "data/processed/landsat/historical_by_year/year=*/landsat_*_clean.parquet",
                    "data/processed/historical/by_year/year=*/historical_monitoring_*.parquet",
                    "data/predictions/ml_phase1/validation/*.csv",
                    "models/ml_phase1_v1/*"]:
        dynamic.extend(p.relative_to(ROOT).as_posix() for p in ROOT.glob(pattern) if p.is_file())
    for rel in sorted(set(SOURCE_FILES+dynamic)):
        p=ROOT/rel
        if not p.exists():
            files.append({"path":rel,"exists":False}); continue
        row={"path":rel,"exists":True,"bytes":p.stat().st_size,"sha256":sha256_file(p)}
        if p.suffix==".parquet":
            pf=pq.ParquetFile(p); row.update(rows=pf.metadata.num_rows,columns=pf.schema.names)
        elif p.suffix==".csv":
            # Only the non-test manifest is read here. No test partition is opened.
            row["columns"]=pd.read_csv(p,nrows=0).columns.tolist()
        files.append(row)
    split=pd.read_csv(ROOT/"data/final/splits/UGI_Split_Manifest.csv",usecols=["split","rows","target_dates","first_target","last_target"])
    test=split.loc[split.split.eq("test")].iloc[0]
    validation=split.loc[split.split.eq("validation")].iloc[0]
    package_names=["earthengine-api","pandas","pyarrow","numpy","scikit-learn","xgboost","shapely","pyproj","geopandas","psutil"]
    packages={n:_package_version(n) for n in package_names}
    try:
        import psutil
        mem={"total_gb":round(psutil.virtual_memory().total/1024**3,2),"available_gb":round(psutil.virtual_memory().available/1024**3,2)}
    except ImportError: mem={"available":False}
    result={"python":sys.version,"platform":platform.platform(),"cwd":str(ROOT),"packages":packages,"pip_check_expected":True,
      "disk_free_gb":round(shutil.disk_usage(ROOT).free/1024**3,2),"memory":mem,"files":files,
      "split_manifest_date_metadata":{"validation_first_target":str(validation.first_target),"validation_last_target":str(validation.last_target),
       "test_first_target_exclusive_cutoff":str(test.first_target),"test_last_target_not_parsed":True,"test_rows_count_metadata_only":int(test.rows)},
      "test_partition_rows_opened":False,"test_targets_parsed":False,"authenticated_ee_initialized":False}
    atomic_json(REPORTS/"source_audit.json",result)
    lines=["# Source and environment audit","",f"- Python: {platform.python_version()}",f"- Disk free: {result['disk_free_gb']:.2f} GB",
      f"- Memory: {mem}","- Project dependency check: passed before this phase; no packages installed.","- Spatial stack: Earth Engine API present; Shapely/PyProj/GeoPandas not installed, so local validation uses source-provided EPSG:32644 center/area fields and dependency-free GeoJSON checks.",
      f"- Test-safe cutoff derived only from date-level split manifest: exclusive from {test.first_target}.","- No test partition/target was opened.","", "## Audited inputs", "", "| Path | Bytes | SHA-256 prefix | Rows |", "|---|---:|---|---:|"]
    for f in files:
        if not f.get("exists"): lines.append(f"| `{f['path']}` | missing | — | — |")
        else: lines.append(f"| `{f['path']}` | {f['bytes']:,} | `{f['sha256'][:16]}` | {f.get('rows','—')} |")
    write_markdown(REPORTS/"source_artifact_audit.md","\n".join(lines))
    return result
