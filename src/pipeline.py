"""Stage commands that run Earth Engine exports in verified, resumable batches."""
from __future__ import annotations

import calendar
import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

import pandas as pd

from src.config import load_config
from src.elevation import OUTPUT_COLUMNS as ELEVATION_COLUMNS, build_elevation_collection
from src.export_manager import ExportManager
from src.landsat import (OUTPUT_COLUMNS as LANDSAT_COLUMNS, QA_AUDIT_COLUMNS as LANDSAT_QA_COLUMNS,
                         build_month_collection as landsat_collection)
from src.preprocessing import clean_satellite, load_batches, save_cleaned_pair
from src.sentinel2 import OUTPUT_COLUMNS as S2_COLUMNS, build_month_collection as sentinel_collection, month_batches
from src.study_area import write_verification_report
from src.weather import collect_pilot_historical_weather


def verify_spatial_assets() -> dict:
    return write_verification_report()


def _export_interval(dataset: str, start: str, end: str, builder: Callable,
                     columns: list[str], *, manager: ExportManager,
                     output_dir: Path, recursion: int = 0) -> list[Path]:
    # The checkpoint key is globally unique; include dataset/revision so a
    # verified Sentinel-2 batch cannot satisfy a different processing version.
    batch_id = f"{dataset}_{start.replace('-', '')}_{end.replace('-', '')}"
    # If an earlier memory failure split this interval and both descendants were
    # completed, reuse their verified files instead of resubmitting the parent.
    state = manager.status(batch_id)
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if state and state["status"] == "failed" and (last - first).days > 1 and recursion < 6:
        midpoint = first + timedelta(days=(last - first).days // 2)
        left = (dataset, start, midpoint.isoformat())
        right = (dataset, midpoint.isoformat(), end)
        if (_interval_outputs_verified(manager, *left, recursion + 1)
                and _interval_outputs_verified(manager, *right, recursion + 1)):
            return (_verified_interval_outputs(manager, *left, recursion + 1)
                    + _verified_interval_outputs(manager, *right, recursion + 1))
    collection = builder(start, end)
    try:
        result = manager.run_table_batch(
            batch_id=batch_id, dataset=dataset, start_date=start, end_date=end,
            collection=collection, selectors=columns, required_columns=columns,
            poll_seconds=20,
        )
        output_dir.mkdir(parents=True, exist_ok=True)
        target = output_dir / f"{batch_id}.csv"
        if result.resolve() != target.resolve():
            target.write_bytes(result.read_bytes())
        return [target]
    except RuntimeError as exc:
        text = str(exc).lower()
        split_markers = ("memory", "too many pixels", "user memory limit", "computed value is too large", "timed out")
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if recursion >= 6 or (last - first).days <= 1 or not any(marker in text for marker in split_markers):
            raise
        midpoint = first + timedelta(days=(last - first).days // 2)
        return (_export_interval(dataset, start, midpoint.isoformat(), builder, columns,
                                 manager=manager, output_dir=output_dir, recursion=recursion + 1)
                + _export_interval(dataset, midpoint.isoformat(), end, builder, columns,
                                   manager=manager, output_dir=output_dir, recursion=recursion + 1))


def _interval_children(dataset: str, start: str, end: str):
    first, last = date.fromisoformat(start), date.fromisoformat(end)
    if (last - first).days <= 1:
        return None
    midpoint = first + timedelta(days=(last - first).days // 2)
    return ((dataset, start, midpoint.isoformat()), (dataset, midpoint.isoformat(), end))


def _interval_outputs_verified(manager: ExportManager, dataset: str, start: str, end: str,
                               recursion: int = 0) -> bool:
    batch_id = f"{dataset}_{start.replace('-', '')}_{end.replace('-', '')}"
    row = manager.status(batch_id)
    if row and row["status"] == "verified" and row.get("output_path"):
        path = Path(row["output_path"])
        if path.is_file() and ExportManager._sha256(path) == row["output_sha256"]:
            return True
    children = _interval_children(dataset, start, end) if recursion < 6 else None
    return bool(children and all(_interval_outputs_verified(manager, *child, recursion + 1)
                                 for child in children))


def _verified_interval_outputs(manager: ExportManager, dataset: str, start: str, end: str,
                               recursion: int = 0) -> list[Path]:
    batch_id = f"{dataset}_{start.replace('-', '')}_{end.replace('-', '')}"
    row = manager.status(batch_id)
    if row and row["status"] == "verified" and row.get("output_path"):
        path = Path(row["output_path"])
        if path.is_file() and ExportManager._sha256(path) == row["output_sha256"]:
            return [path]
    children = _interval_children(dataset, start, end)
    if not children or recursion >= 6:
        raise RuntimeError(f"Verified checkpoint output unavailable for {batch_id}")
    return (_verified_interval_outputs(manager, *children[0], recursion + 1)
            + _verified_interval_outputs(manager, *children[1], recursion + 1))


def collect_monthly(dataset: str, start: str, end: str, builder: Callable, columns: list[str],
                    *, output_dir: str | Path | None = None) -> list[Path]:
    cfg = load_config()
    manager = ExportManager(output_dir=Path(cfg["paths"]["raw"]))
    destination = Path(output_dir or Path(cfg["paths"]["raw"]) / dataset)
    outputs = []
    for batch_start, batch_end in month_batches(start, end):
        outputs.extend(_export_interval(dataset, batch_start, batch_end, builder, columns,
                                        manager=manager, output_dir=destination))
    return outputs


def check_sentinel_reference() -> dict:
    """Export one known date first and compare it with the user's earlier measurements."""
    import ee
    from src.sentinel2 import build_month_collection

    day = "2025-04-23"
    end = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    cfg = load_config()
    collection = build_month_collection(day, end)
    count = collection.size().getInfo()
    if count != 2400:
        raise ValueError(f"Expected one row per grid cell on the reference date; got {count}")
    manager = ExportManager(database="checkpoints/exports.sqlite", output_dir="data/interim/reference")
    result_path = manager.run_table_batch(
        batch_id=f"reference_v4_{day.replace('-', '')}", dataset="s2_reference_v4",
        start_date=day, end_date=end, collection=collection, selectors=S2_COLUMNS,
        required_columns=S2_COLUMNS, drive_folder="Urban_Green_Intelligence", poll_seconds=15,
        expected_record_count=2400,
    )
    frame = pd.read_csv(result_path, dtype={"grid_id": "string"})
    if len(frame) != 2400 or frame["grid_id"].nunique() != 2400:
        raise ValueError("Reference Sentinel-2 export did not contain exactly 2,400 unique grid records")
    reference = {"NDVI": 0.3498865693389711, "NDBI": -0.030915704748988037,
                 "NDWI": -0.3889401243433828}
    comparison = {}
    for column, expected in reference.items():
        actual = pd.to_numeric(frame[column], errors="coerce").mean()
        comparison[column] = {"expected": expected, "actual": float(actual), "delta": float(actual - expected)}
    valid_rows = int(pd.to_numeric(frame["valid_fraction"], errors="coerce").ge(cfg["project"]["minimum_valid_fraction"]).sum())
    granules = sorted(pd.to_numeric(frame["granule_count"], errors="coerce").dropna().unique().tolist())
    result = {"date": day, "rows": len(frame), "unique_grid_ids": int(frame["grid_id"].nunique()),
              "valid_rows_80pct": valid_rows, "granule_counts": granules,
              "reference_comparison": comparison, "source_file": str(result_path)}
    result["review_flag"] = any(
        not math.isfinite(item["actual"]) or not math.isfinite(item["delta"])
        or abs(item["delta"]) > 0.10
        for item in comparison.values()
    )
    report = Path("reports/sentinel2_reference_check.json")
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2), encoding="utf-8")
    if result["review_flag"]:
        raise ValueError("Reference index means differ by more than 0.10; inspect report before collection")
    return result


def collect_satellite_pilot(skip_reference_check: bool = False) -> dict:
    cfg = load_config()
    project = cfg["project"]
    reference = None if skip_reference_check else check_sentinel_reference()
    start, end = project["satellite_lookback_start"], project["pilot_end_exclusive"]
    s2 = collect_sentinel2_lookback()
    landsat = collect_landsat_lookback()
    return {"reference_check": reference, "sentinel2_batches": [str(p) for p in s2],
            "landsat_batches": [str(p) for p in landsat]}


def collect_sentinel2_lookback() -> list[Path]:
    cfg = load_config()["project"]
    return collect_monthly("sentinel2_v4", cfg["satellite_lookback_start"], cfg["pilot_end_exclusive"],
                           sentinel_collection, S2_COLUMNS)


def collect_landsat_lookback() -> list[Path]:
    cfg = load_config()["project"]
    return collect_monthly("landsat", cfg["satellite_lookback_start"], cfg["pilot_end_exclusive"],
                           landsat_collection, LANDSAT_COLUMNS)


def collect_landsat_qa_audit() -> list[Path]:
    """Collect per-mask counterfactual coverage metrics for the existing Jan-Jun scenes."""
    from functools import partial
    cfg = load_config()["project"]
    builder = partial(landsat_collection, qa_audit=True)
    return collect_monthly("landsat_qa_audit", cfg["satellite_lookback_start"],
                           cfg["pilot_end_exclusive"], builder, LANDSAT_QA_COLUMNS)


def collect_elevation() -> Path:
    manager = ExportManager(output_dir="data/raw")
    return manager.run_table_batch(
        batch_id="static_grid_v1", dataset="elevation", start_date="static", end_date="static",
        collection=build_elevation_collection(), selectors=ELEVATION_COLUMNS,
        required_columns=ELEVATION_COLUMNS, poll_seconds=15, expected_record_count=2400,
    )


def collect_weather_pilot() -> pd.DataFrame:
    return collect_pilot_historical_weather()


def clean_pilot_sources() -> dict[str, Path]:
    cfg = load_config()
    raw_dir = Path(cfg["paths"]["raw"])
    results = {}
    for dataset in ("sentinel2", "landsat"):
        source_dataset = "sentinel2_v4" if dataset == "sentinel2" else dataset
        raw = load_batches(raw_dir / source_dataset)
        # Prevent the April reference verification copy from being included twice.
        accepted, rejected = clean_satellite(
            raw, minimum_valid_fraction=float(cfg["project"]["minimum_valid_fraction"]), dataset=dataset,
        )
        output_dir = Path(cfg["paths"]["processed"]) / dataset
        save_cleaned_pair(accepted, rejected, output_dir, "pilot_with_lookback")
        results[dataset] = output_dir / "pilot_with_lookback_clean.parquet"
    return results
