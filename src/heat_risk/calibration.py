"""Frozen, acquisition-balanced seasonal LST reference calibration."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.app_data.common import ROOT
from src.heat_risk import METHODOLOGY_VERSION

HISTORICAL_ROOT = ROOT / "data/processed/landsat/historical_by_year"
SPLIT_MANIFEST = ROOT / "data/final/splits/UGI_Split_Manifest.csv"
OUTPUT_ROOT = ROOT / "data/app/heat_risk_v1"
REPORT_ROOT = ROOT / "reports/heat_risk_v1"
HISTORICAL_COLUMNS = [
    "grid_id", "region_id", "region_name", "acquisition_time_utc",
    "product_generated_ms", "LST_Celsius", "quality_pass",
]
SEASONS = {
    "DJF": (12, 1, 2),
    "MAM": (3, 4, 5),
    "JJA": (6, 7, 8),
    "SON": (9, 10, 11),
}
MONTH_TO_SEASON = {month: season for season, months in SEASONS.items() for month in months}
MINIMUM_SUPPORT = {
    "distinct_acquisitions": 5,
    "distinct_grid_cells": 100,
    "accepted_grid_acquisition_observations": 500,
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def validation_issue_cutoff(split_manifest: Path = SPLIT_MANIFEST) -> pd.Timestamp:
    """Read the earliest validation issue time from frozen split metadata only."""
    manifest = pd.read_csv(split_manifest)
    row = manifest.loc[manifest["split"].astype(str).str.lower().eq("validation")]
    if len(row) != 1:
        raise ValueError("Frozen split manifest must contain one validation row")
    cutoff = pd.to_datetime(row.iloc[0]["earliest_issue"], utc=True, errors="coerce")
    if pd.isna(cutoff):
        raise ValueError("Frozen validation earliest_issue is missing or invalid")
    return cutoff


def season_for_month(month: int) -> str:
    try:
        return MONTH_TO_SEASON[int(month)]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid acquisition month: {month!r}") from exc


def weighted_inverse_cdf(values: Iterable[float], weights: Iterable[float], q: float) -> float:
    """Return the smallest sorted value whose cumulative weight reaches q*total."""
    x = np.asarray(list(values), dtype=np.float64)
    w = np.asarray(list(weights), dtype=np.float64)
    if not 0 <= q <= 1:
        raise ValueError("q must be in [0, 1]")
    if len(x) == 0 or len(x) != len(w):
        raise ValueError("values and weights must be non-empty and have equal length")
    valid = np.isfinite(x) & np.isfinite(w) & (w > 0)
    x, w = x[valid], w[valid]
    if len(x) == 0:
        raise ValueError("At least one finite value with positive finite weight is required")
    order = np.argsort(x, kind="mergesort")
    x, w = x[order], w[order]
    threshold = q * float(w.sum())
    index = min(int(np.searchsorted(np.cumsum(w), threshold, side="left")), len(x) - 1)
    return float(x[index])


def collapse_grid_acquisition_duplicates(frame: pd.DataFrame) -> pd.DataFrame:
    """Median-collapse duplicate grid/acquisition records after QA filtering."""
    required = {"grid_id", "region_id", "region_name", "acquisition_time", "available_at", "LST_Celsius"}
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Historical frame missing columns: {sorted(missing)}")
    usable = frame.dropna(subset=["grid_id", "region_name", "acquisition_time", "available_at", "LST_Celsius"]).copy()
    usable = usable[np.isfinite(pd.to_numeric(usable["LST_Celsius"], errors="coerce"))]
    usable["acquisition_month_ist"] = usable["acquisition_time"].dt.tz_convert("Asia/Kolkata").dt.month
    usable["season"] = usable["acquisition_month_ist"].map(MONTH_TO_SEASON)
    if usable["season"].isna().any():
        raise ValueError("Could not assign a season to an eligible Landsat acquisition")
    return (
        usable.groupby(
            ["grid_id", "region_id", "region_name", "acquisition_time", "season"],
            as_index=False,
            dropna=False,
        )
        .agg(
            LST_Celsius=("LST_Celsius", "median"),
            available_at=("available_at", "max"),
            duplicate_source_rows=("LST_Celsius", "size"),
        )
        .sort_values(["season", "acquisition_time", "grid_id"], kind="mergesort")
        .reset_index(drop=True)
    )


def load_eligible_historical(
    cutoff: pd.Timestamp,
    source_root: Path = HISTORICAL_ROOT,
) -> tuple[pd.DataFrame, dict]:
    """Load accepted historical observations strictly available before cutoff.

    Source records are filtered on quality_pass, finite LST, acquisition < cutoff,
    and estimated availability (product generation + 24 h) < cutoff. Duplicate
    grid/acquisition rows are then median-collapsed as in the project climatology.
    """
    paths = sorted(source_root.glob("year=*/landsat_*_clean.parquet"))
    if not paths:
        raise FileNotFoundError(f"No annual clean Landsat partitions under {source_root}")
    counts = {
        "source_partitions": len(paths), "source_rows": 0, "quality_pass_rows": 0,
        "finite_lst_rows": 0, "valid_timestamp_rows": 0,
        "eligible_before_cutoff_rows": 0, "eligible_after_duplicate_collapse": 0,
    }
    parts = []
    source_records = []
    for path in paths:
        parquet = pq.ParquetFile(path)
        columns = set(parquet.schema.names)
        missing = set(HISTORICAL_COLUMNS) - columns
        if missing:
            raise ValueError(f"{path} missing calibration columns: {sorted(missing)}")
        part = parquet.read(columns=HISTORICAL_COLUMNS).to_pandas()
        counts["source_rows"] += len(part)
        quality = part["quality_pass"].fillna(False).astype(bool)
        counts["quality_pass_rows"] += int(quality.sum())
        part = part.loc[quality].copy()
        part["LST_Celsius"] = pd.to_numeric(part["LST_Celsius"], errors="coerce")
        finite_lst = np.isfinite(part["LST_Celsius"].to_numpy(dtype=float))
        counts["finite_lst_rows"] += int(finite_lst.sum())
        part = part.loc[finite_lst].copy()
        part["acquisition_time"] = pd.to_datetime(
            pd.to_numeric(part["acquisition_time_utc"], errors="coerce"),
            unit="ms", utc=True, errors="coerce",
        )
        generated = pd.to_datetime(
            pd.to_numeric(part["product_generated_ms"], errors="coerce"),
            unit="ms", utc=True, errors="coerce",
        )
        part["available_at"] = generated + pd.Timedelta(hours=24)
        valid_time = part["acquisition_time"].notna() & part["available_at"].notna()
        counts["valid_timestamp_rows"] += int(valid_time.sum())
        part = part.loc[valid_time].copy()
        eligible = part["acquisition_time"].lt(cutoff) & part["available_at"].lt(cutoff)
        counts["eligible_before_cutoff_rows"] += int(eligible.sum())
        part = part.loc[eligible].copy()
        parts.append(part)
        try:
            artifact_id = path.relative_to(ROOT).as_posix()
        except ValueError:
            artifact_id = path.as_posix()
        source_records.append({
            "artifact_id": artifact_id,
            "sha256": sha256_file(path),
            "file_size_bytes": path.stat().st_size,
            "source_rows_in_partition": int(parquet.metadata.num_rows),
        })
    joined = pd.concat(parts, ignore_index=True)
    eligible = collapse_grid_acquisition_duplicates(joined)
    counts["eligible_after_duplicate_collapse"] = len(eligible)
    counts["duplicate_rows_collapsed"] = counts["eligible_before_cutoff_rows"] - len(eligible)
    audit = {
        **counts,
        "source_artifacts": source_records,
        "quality_rule": "quality_pass is true and LST_Celsius is finite",
        "availability_rule": "acquisition_time < cutoff and product_generated_ms + 24 hours < cutoff",
        "duplicate_rule": "median LST per grid_id, region_id, region_name, exact acquisition_time, and season",
    }
    return eligible, audit


def _support(frame: pd.DataFrame) -> dict:
    return {
        "accepted_grid_acquisition_observations": int(len(frame)),
        "distinct_acquisitions": int(frame["acquisition_time"].nunique()),
        "distinct_grid_cells": int(frame["grid_id"].nunique()),
        "first_acquisition_utc": frame["acquisition_time"].min().isoformat() if len(frame) else None,
        "last_acquisition_utc": frame["acquisition_time"].max().isoformat() if len(frame) else None,
        "first_estimated_available_at_utc": frame["available_at"].min().isoformat() if len(frame) else None,
        "last_estimated_available_at_utc": frame["available_at"].max().isoformat() if len(frame) else None,
    }


def calibrate_seasons(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Calculate acquisition-balanced study-wide thresholds and support audit."""
    threshold_rows = []
    support = {"minimum_support_rule": MINIMUM_SUPPORT, "seasons": {}}
    region_rows = []
    for season in SEASONS:
        seasonal = frame.loc[frame["season"].eq(season)].copy()
        counts = _support(seasonal)
        supported = (
            counts["distinct_acquisitions"] >= MINIMUM_SUPPORT["distinct_acquisitions"]
            and counts["distinct_grid_cells"] >= MINIMUM_SUPPORT["distinct_grid_cells"]
            and counts["accepted_grid_acquisition_observations"] >= MINIMUM_SUPPORT["accepted_grid_acquisition_observations"]
        )
        counts["support_status"] = "supported" if supported else "insufficient_historical_support"
        support["seasons"][season] = counts
        acquisition_sizes = seasonal.groupby("acquisition_time")["grid_id"].transform("size") if len(seasonal) else pd.Series(dtype=float)
        weights = 1.0 / acquisition_sizes.to_numpy(dtype=float) if len(seasonal) else np.array([], dtype=float)
        p50 = weighted_inverse_cdf(seasonal["LST_Celsius"], weights, 0.50) if supported else np.nan
        p90 = weighted_inverse_cdf(seasonal["LST_Celsius"], weights, 0.90) if supported else np.nan
        valid_thresholds = bool(supported and np.isfinite(p50) and np.isfinite(p90) and p50 < p90)
        if supported and not valid_thresholds:
            counts["support_status"] = "invalid_threshold_calibration"
            support["seasons"][season]["support_status"] = "invalid_threshold_calibration"
        unweighted_p50 = float(seasonal["LST_Celsius"].quantile(0.50, interpolation="linear")) if len(seasonal) else np.nan
        unweighted_p90 = float(seasonal["LST_Celsius"].quantile(0.90, interpolation="linear")) if len(seasonal) else np.nan
        threshold_rows.append({
            "methodology_version": METHODOLOGY_VERSION,
            "season": season,
            "season_months": ",".join(map(str, SEASONS[season])),
            "p50_celsius": float(p50) if valid_thresholds else np.nan,
            "p90_celsius": float(p90) if valid_thresholds else np.nan,
            "unweighted_p50_diagnostic_celsius": unweighted_p50,
            "unweighted_p90_diagnostic_celsius": unweighted_p90,
            "threshold_status": counts["support_status"],
            "quantile_method": "acquisition-balanced weighted inverse empirical CDF; smallest value with cumulative weight >= q * total weight",
            "acquisition_weight": "each acquisition has total weight 1; each collapsed grid observation within it receives 1 / acquisition_grid_count",
        })
        for region in sorted(frame["region_name"].dropna().astype(str).unique()):
            regional = seasonal.loc[seasonal["region_name"].eq(region)]
            rcounts = _support(regional)
            region_rows.append({"season": season, "region_name": region, **rcounts})
    thresholds = pd.DataFrame(threshold_rows)
    regions = pd.DataFrame(region_rows)
    support["study_area_support"] = _support(frame)
    support["region_support"] = region_rows
    return thresholds, support, regions


def build_calibration() -> dict:
    cutoff = validation_issue_cutoff()
    historical, audit = load_eligible_historical(cutoff)
    thresholds, support, region_support = calibrate_seasons(historical)
    source_hashes = [{"artifact_id": x["artifact_id"], "sha256": x["sha256"]} for x in audit["source_artifacts"]]
    threshold_records = []
    for record in thresholds.to_dict(orient="records"):
        threshold_records.append({key: (None if pd.isna(value) else value) for key, value in record.items()})
    artifact = {
        "methodology_version": METHODOLOGY_VERSION,
        "reference_cutoff_utc": cutoff.isoformat(),
        "reference_cutoff_source": "data/final/splits/UGI_Split_Manifest.csv validation.earliest_issue (frozen split metadata)",
        "reference_cutoff_independent_check": "matches the application archive minimum validation issue metadata; prediction rows were not used to determine cutoff",
        "source_artifacts": audit["source_artifacts"],
        "source_hashes": source_hashes,
        "season_definitions": {k: list(v) for k, v in SEASONS.items()},
        "season_timezone": "Asia/Kolkata local acquisition month",
        "percentiles": {"P50": 0.50, "P90": 0.90},
        "weighting_method": "Each eligible acquisition has equal total weight; each median-collapsed grid-acquisition observation within an acquisition receives equal share of that acquisition weight.",
        "weighted_quantile_convention": "weighted inverse empirical CDF: smallest observed value whose cumulative weight is greater than or equal to q times total weight; stable mergesort for ties",
        "deduplication_method": "Median LST for duplicate records sharing grid_id, region_id, region_name and exact acquisition timestamp, after quality and temporal eligibility filtering.",
        "quality_and_temporal_eligibility": audit["quality_rule"] + "; " + audit["availability_rule"],
        "support_minimums": MINIMUM_SUPPORT,
        "support": support,
        "thresholds": threshold_records,
        "classification_boundaries": {"predicted_lst < P50": "low", "P50 <= predicted_lst < P90": "moderate", "predicted_lst >= P90": "high", "missing_non_finite_unsupported_or_invalid": "no_data"},
        "limitations": [
            "Categories describe predicted Landsat land-surface temperature relative to historical study-area conditions, not air temperature or independently validated human health risk.",
            "Landsat scenes are clear-sky daytime snapshots and not daily maximum temperature.",
            "Product generation plus 24 hours is a conservative estimated availability bound, not measured per-asset publication time.",
            "Minimum support values are engineering safeguards, not externally validated scientific standards.",
        ],
    }
    return {"cutoff": cutoff, "historical": historical, "audit": audit, "thresholds": thresholds, "support": support, "region_support": region_support, "artifact": artifact}


def write_calibration_artifacts(result: dict) -> None:
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    REPORT_ROOT.mkdir(parents=True, exist_ok=True)
    result["thresholds"].to_csv(OUTPUT_ROOT / "seasonal_thresholds.csv", index=False, float_format="%.10f")
    result["thresholds"].to_csv(REPORT_ROOT / "seasonal_thresholds.csv", index=False, float_format="%.10f")
    (OUTPUT_ROOT / "seasonal_thresholds.json").write_text(
        json.dumps(result["artifact"]["thresholds"], indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    (OUTPUT_ROOT / "classification_manifest.json").write_text(
        json.dumps(result["artifact"], indent=2, allow_nan=False, default=str) + "\n", encoding="utf-8"
    )
    (REPORT_ROOT / "historical_reference_audit.json").write_text(
        json.dumps(result["audit"], indent=2, allow_nan=False, default=str) + "\n", encoding="utf-8"
    )
    result["region_support"].to_csv(REPORT_ROOT / "seasonal_regional_support.csv", index=False)
    lines = [
        "# Historical reference audit — Heat Risk v1",
        "",
        f"- Reference cutoff: `{result['cutoff'].isoformat()}` (earliest validation issue from frozen split metadata).",
        "- Historical observations were calibrated before reading archived validation prediction rows or calculating validation classifications.",
        f"- Source rows across {result['audit']['source_partitions']} annual accepted Landsat partitions: {result['audit']['source_rows']:,}.",
        f"- Quality-passed rows: {result['audit']['quality_pass_rows']:,}; finite LST rows: {result['audit']['finite_lst_rows']:,}.",
        f"- Eligible rows strictly before both acquisition and estimated availability cutoffs: {result['audit']['eligible_before_cutoff_rows']:,}.",
        f"- Median-collapsed grid-acquisition observations: {result['audit']['eligible_after_duplicate_collapse']:,}.",
        "- Estimated availability is product generation time + 24 hours, following the existing project assumption.",
        "- Eligibility requires both acquisition time `< cutoff` and estimated availability `< cutoff`; equality is excluded.",
        "- Quality requires `quality_pass=true` and finite Celsius LST.",
        "- Duplicate keys are median-collapsed by grid, region, and exact acquisition timestamp.",
        "",
        "## Study-wide support by season",
        "",
        "| Season | Acquisitions | Grids | Grid-acquisition observations | Historical range (UTC) | Status |",
        "|---|---:|---:|---:|---|---|",
    ]
    for season, stats in result["support"]["seasons"].items():
        lines.append(
            f"| {season} | {stats['distinct_acquisitions']:,} | {stats['distinct_grid_cells']:,} | "
            f"{stats['accepted_grid_acquisition_observations']:,} | {stats['first_acquisition_utc']} to {stats['last_acquisition_utc']} | {stats['support_status']} |"
        )
    lines += [
        "",
        "Support requires at least five acquisitions, 100 distinct grids, and 500 collapsed grid-acquisition observations. These are engineering safeguards, not externally validated standards.",
        "Regional support by season is in `seasonal_regional_support.csv`.",
        "",
        "## Frozen threshold rule",
        "",
        "Thresholds are shared across all regions and models. For each eligible acquisition, every retained grid observation receives weight `1 / number_of_grid_observations_in_that_acquisition`; therefore each acquisition contributes total weight 1. The weighted inverse empirical CDF is the smallest observed Celsius value whose cumulative weight is at least `q × total_weight`.",
        "",
        "Unweighted linear-interpolation P50/P90 values are diagnostics only. No validation labels or validation metrics were used to select thresholds.",
        "",
        "## Thresholds",
        "",
        "| Season | P50 °C | P90 °C | Weighted status | Unweighted P50 °C | Unweighted P90 °C |",
        "|---|---:|---:|---|---:|---:|",
    ]
    for row in result["thresholds"].to_dict(orient="records"):
        fmt = lambda x: "unavailable" if pd.isna(x) else f"{x:.4f}"
        lines.append(f"| {row['season']} | {fmt(row['p50_celsius'])} | {fmt(row['p90_celsius'])} | {row['threshold_status']} | {fmt(row['unweighted_p50_diagnostic_celsius'])} | {fmt(row['unweighted_p90_diagnostic_celsius'])} |")
    lines += [
        "",
        "Any season below minimum support or with P50 >= P90 is unavailable and must classify as `no_data`. Thresholds are frozen before validation classification evaluation.",
    ]
    (REPORT_ROOT / "historical_reference_audit.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (REPORT_ROOT / "threshold_calibration_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

