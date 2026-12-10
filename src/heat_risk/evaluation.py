"""Apply the frozen thresholds to archived validation-only predictions."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from src.app_data.common import ROOT
from src.heat_risk import METHODOLOGY_VERSION
from src.heat_risk.calibration import REPORT_ROOT, sha256_file
from src.heat_risk.classifier import CATEGORIES, classify_series, season_from_acquisition, thresholds_from_manifest

PREDICTIONS = ROOT / "data/app/v1/forecasting/archived_validation_predictions.parquet"
THRESHOLD_MANIFEST = ROOT / "data/app/heat_risk_v1/classification_manifest.json"
DERIVED_PATH = ROOT / "data/app/heat_risk_v1/archived_validation_classifications.parquet"


def _category_metrics(frame: pd.DataFrame) -> dict:
    eligible = frame.loc[frame.predicted_category.isin(CATEGORIES) & frame.observed_category.isin(CATEGORIES)]
    n = len(eligible)
    result = {
        "records": int(len(frame)), "classified_records": int(n),
        "unavailable_records": int(len(frame) - n),
        "accuracy": np.nan, "balanced_accuracy": np.nan, "macro_precision": np.nan,
        "macro_recall": np.nan, "macro_f1": np.nan, "weighted_f1": np.nan,
        "high_category_precision": np.nan, "high_category_recall": np.nan,
    }
    for category in CATEGORIES:
        result[f"support_{category}"] = int((eligible.observed_category == category).sum())
        result[f"predicted_{category}"] = int((eligible.predicted_category == category).sum())
        result[f"{category}_precision"] = np.nan
        result[f"{category}_recall"] = np.nan
        result[f"{category}_f1"] = np.nan
    if n == 0:
        return result
    result["accuracy"] = float(eligible.predicted_category.eq(eligible.observed_category).mean())
    precisions, recalls, f1s, supports = [], [], [], []
    for category in CATEGORIES:
        actual = eligible.observed_category.eq(category).to_numpy()
        predicted = eligible.predicted_category.eq(category).to_numpy()
        tp = int((actual & predicted).sum())
        fp = int((~actual & predicted).sum())
        fn = int((actual & ~predicted).sum())
        true_support = int(actual.sum())
        predicted_support = int(predicted.sum())
        precision = tp / predicted_support if predicted_support else np.nan
        recall = tp / true_support if true_support else np.nan
        f1_denominator = 2 * tp + fp + fn
        f1 = 2 * tp / f1_denominator if f1_denominator else np.nan
        result[f"{category}_precision"] = precision
        result[f"{category}_recall"] = recall
        result[f"{category}_f1"] = f1
        if np.isfinite(precision): precisions.append(precision)
        if np.isfinite(recall): recalls.append(recall)
        if np.isfinite(f1):
            f1s.append(f1)
            supports.append(true_support)
    result["balanced_accuracy"] = float(np.mean(recalls)) if recalls else np.nan
    result["macro_precision"] = float(np.mean(precisions)) if precisions else np.nan
    result["macro_recall"] = float(np.mean(recalls)) if recalls else np.nan
    result["macro_f1"] = float(np.mean(f1s)) if f1s else np.nan
    result["weighted_f1"] = float(np.average(f1s, weights=supports)) if supports and sum(supports) else np.nan
    result["high_category_precision"] = result["high_precision"]
    result["high_category_recall"] = result["high_recall"]
    return result


def _metric_table(frame: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    rows = []
    for key, group in frame.groupby(group_columns, dropna=False, sort=True):
        keys = key if isinstance(key, tuple) else (key,)
        row = dict(zip(group_columns, keys))
        row.update(_category_metrics(group))
        row["unique_target_acquisitions"] = int(group.target_acquisition_time_utc.nunique())
        rows.append(row)
    return pd.DataFrame(rows)


def _confusion_table(frame: pd.DataFrame, group_columns: list[str]) -> pd.DataFrame:
    rows = []
    for key, group in frame.groupby(group_columns, dropna=False, sort=True):
        keys = key if isinstance(key, tuple) else (key,)
        group_meta = dict(zip(group_columns, keys))
        eligible = group.loc[group.predicted_category.isin(CATEGORIES) & group.observed_category.isin(CATEGORIES)]
        for actual in CATEGORIES:
            for predicted in CATEGORIES:
                rows.append({**group_meta, "observed_category": actual, "predicted_category": predicted,
                             "count": int(((eligible.observed_category == actual) & (eligible.predicted_category == predicted)).sum())})
    return pd.DataFrame(rows)


def classify_validation(frame: pd.DataFrame, thresholds: dict[str, dict]) -> pd.DataFrame:
    if "temporal_split" not in frame or not frame.temporal_split.astype(str).eq("validation").all():
        raise ValueError("Only records explicitly marked validation may be classified")
    if frame.get("actual_is_retrospective_outcome", pd.Series(False, index=frame.index)).fillna(False).astype(bool).ne(True).any():
        raise ValueError("Archived actuals must be explicitly marked retrospective")
    required = {
        "record_id", "grid_id", "region_id", "region_name", "model_name", "model_version",
        "forecast_issue_time", "target_acquisition_time", "target_time", "forecast_horizon_hours",
        "predicted_LST_Celsius", "actual_LST_Celsius",
    }
    missing = required - set(frame.columns)
    if missing:
        raise ValueError(f"Validation predictions missing required columns: {sorted(missing)}")
    if frame.duplicated(["model_name", "record_id"]).any():
        raise ValueError("Duplicate model-record validation key")
    target_acq = pd.to_datetime(frame.target_acquisition_time, utc=True, errors="coerce")
    season = target_acq.map(season_from_acquisition)
    out = pd.DataFrame(index=frame.index)
    preserved = [
        "record_id", "grid_id", "region_id", "region_name", "model_name", "model_version",
        "forecast_issue_time", "target_acquisition_time", "target_time", "forecast_horizon_hours",
        "predicted_LST_Celsius", "actual_LST_Celsius",
    ]
    for column in preserved:
        out[column] = frame[column]
    if "NDVI" in frame.columns:
        out["NDVI"] = pd.to_numeric(frame["NDVI"], errors="coerce")
    out["season"] = season
    out["p50_celsius"] = [thresholds.get(s, {}).get("p50_celsius") if thresholds.get(s, {}).get("threshold_status") == "supported" else None for s in season]
    out["p90_celsius"] = [thresholds.get(s, {}).get("p90_celsius") if thresholds.get(s, {}).get("threshold_status") == "supported" else None for s in season]
    out["threshold_methodology_version"] = METHODOLOGY_VERSION
    predicted_values = pd.to_numeric(frame.predicted_LST_Celsius, errors="coerce")
    statuses = []
    for s, value in zip(season, predicted_values):
        threshold_status = thresholds.get(s, {}).get("threshold_status")
        if threshold_status == "insufficient_historical_support":
            statuses.append("insufficient_historical_support")
        elif threshold_status != "supported":
            statuses.append("invalid_threshold_calibration")
        elif not np.isfinite(value):
            statuses.append("missing_prediction")
        else:
            statuses.append("available")
    out["classification_status"] = statuses
    out["predicted_category"] = classify_series(predicted_values, season, thresholds)
    out["observed_category_retrospective"] = classify_series(pd.to_numeric(frame.actual_LST_Celsius, errors="coerce"), season, thresholds)
    available = out.predicted_category.isin(CATEGORIES) & out.observed_category_retrospective.isin(CATEGORIES)
    out["category_agreement"] = pd.Series(pd.NA, index=out.index, dtype="boolean")
    out.loc[available, "category_agreement"] = out.loc[available, "predicted_category"].eq(out.loc[available, "observed_category_retrospective"])
    out = out.rename(columns={"observed_category_retrospective": "observed_category"})
    out["actual_is_retrospective_evaluation_only"] = True
    return out.reset_index(drop=True)


def _json_number(value):
    if isinstance(value, (np.integer,)): return int(value)
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (np.bool_,)): return bool(value)
    if pd.isna(value): return None
    return value


def _markdown_table(frame: pd.DataFrame) -> str:
    """Render small report tables without adding the optional tabulate package."""
    columns = [str(column) for column in frame.columns]
    def cell(value):
        if pd.isna(value): return ""
        if isinstance(value, (float, np.floating)): return f"{float(value):.4f}"
        return str(value).replace("|", "\\|").replace("\n", " ")
    rows = [[cell(value) for value in row] for row in frame.itertuples(index=False, name=None)]
    return "\n".join([
        "| " + " | ".join(columns) + " |",
        "|" + "|".join(["---"] * len(columns)) + "|",
        *["| " + " | ".join(row) + " |" for row in rows],
    ])


def write_evaluation() -> dict:
    manifest = json.loads(THRESHOLD_MANIFEST.read_text(encoding="utf-8"))
    thresholds = thresholds_from_manifest(manifest)
    original = pd.read_parquet(PREDICTIONS)
    result = classify_validation(original, thresholds)
    geometry = json.loads((ROOT / "data/app/v1/geometry/grid_100m.geojson").read_text(encoding="utf-8"))
    geometry_ids = {feature.get("properties", {}).get("grid_id") for feature in geometry.get("features", [])}
    if len(geometry_ids) != 2400 or set(result.grid_id) - geometry_ids:
        raise ValueError("Validation grid ID is not associated with the authoritative 2,400-cell catalog")
    groupable = result.copy()
    groupable["target_acquisition_time_utc"] = pd.to_datetime(groupable.target_acquisition_time, utc=True).dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    groupable = groupable.rename(columns={"observed_category": "observed_category", "predicted_category": "predicted_category"})
    groupable["observed_category"] = groupable.observed_category
    groupable["predicted_category"] = groupable.predicted_category
    metric_frame = groupable.copy()
    all_metrics = _metric_table(metric_frame, ["model_name"])
    by_horizon = _metric_table(metric_frame, ["model_name", "forecast_horizon_hours"])
    by_region = _metric_table(metric_frame, ["model_name", "region_name"])
    by_acquisition = _metric_table(metric_frame, ["model_name", "target_acquisition_time_utc"])
    acquisition_balanced = []
    metric_names = ["accuracy", "balanced_accuracy", "macro_precision", "macro_recall", "macro_f1", "weighted_f1", "high_category_precision", "high_category_recall"]
    for model, group in by_acquisition.groupby("model_name", sort=True):
        row = {"model_name": model, "independent_target_acquisitions": int(group.target_acquisition_time_utc.nunique())}
        for metric in metric_names:
            row[metric] = float(group[metric].mean()) if group[metric].notna().any() else np.nan
        acquisition_balanced.append(row)
    acquisition_balanced = pd.DataFrame(acquisition_balanced)
    cm = pd.concat([
        _confusion_table(metric_frame, ["model_name"]).assign(scope="overall"),
        _confusion_table(metric_frame, ["model_name", "forecast_horizon_hours"]).assign(scope="horizon"),
        _confusion_table(metric_frame, ["model_name", "region_name"]).assign(scope="region"),
        _confusion_table(metric_frame, ["model_name", "target_acquisition_time_utc"]).assign(scope="target_acquisition"),
    ], ignore_index=True, sort=False)
    REPORT_ROOT.mkdir(parents=True, exist_ok=True)
    result.to_parquet(DERIVED_PATH, index=False, compression="zstd")
    all_metrics.to_csv(REPORT_ROOT / "classification_metrics.csv", index=False, float_format="%.8f")
    by_horizon.to_csv(REPORT_ROOT / "classification_metrics_by_horizon.csv", index=False, float_format="%.8f")
    by_region.to_csv(REPORT_ROOT / "classification_metrics_by_region.csv", index=False, float_format="%.8f")
    by_acquisition.to_csv(REPORT_ROOT / "classification_metrics_by_acquisition.csv", index=False, float_format="%.8f")
    acquisition_balanced.to_csv(REPORT_ROOT / "classification_metrics_acquisition_balanced.csv", index=False, float_format="%.8f")
    cm.to_csv(REPORT_ROOT / "classification_confusion_matrices.csv", index=False)
    _write_error_analysis(result, by_horizon, by_region, by_acquisition)
    _write_figures(cm)
    artifact = {
        "methodology_version": METHODOLOGY_VERSION,
        "threshold_manifest_sha256": sha256_file(THRESHOLD_MANIFEST),
        "source_prediction_artifact": PREDICTIONS.relative_to(ROOT).as_posix(),
        "source_prediction_sha256": sha256_file(PREDICTIONS),
        "source_partition_verified": "all rows explicitly marked validation; no test rows or targets loaded",
        "derived_artifact": DERIVED_PATH.relative_to(ROOT).as_posix(),
        "derived_sha256": sha256_file(DERIVED_PATH),
        "record_count": int(len(result)),
        "unique_model_record_keys": int(result[["model_name", "record_id"]].drop_duplicates().shape[0]),
        "unique_target_acquisitions": int(result.target_acquisition_time.nunique()),
        "unique_grid_ids": int(result.grid_id.nunique()),
        "unmatched_authoritative_geometry_ids": 0,
        "category_rows": result.predicted_category.value_counts(dropna=False).to_dict(),
        "observed_category_rows": result.observed_category.value_counts(dropna=False).to_dict(),
        "classification_status_rows": result.classification_status.value_counts(dropna=False).to_dict(),
        "zero_division_policy": "Undefined precision/recall/F1 values are null when their denominator/support is zero. Macro precision averages defined classes; macro recall averages classes with observed support; macro F1 averages classes with actual or predicted support. Balanced accuracy averages recalls only over classes present in observed labels.",
        "acquisition_balancing": "Compute each model's metrics separately for each target acquisition, then report the unweighted mean across acquisitions; rows/horizons/grids within each acquisition do not increase its metric weight.",
        "held_out_test_accessed": False,
    }
    (REPORT_ROOT / "classification_evaluation_manifest.json").write_text(json.dumps(artifact, indent=2, default=_json_number, allow_nan=False) + "\n", encoding="utf-8")
    return {"artifact": artifact, "metrics": all_metrics, "by_horizon": by_horizon, "by_region": by_region,
            "by_acquisition": by_acquisition, "acquisition_balanced": acquisition_balanced, "confusion": cm, "classified": result}


def _write_error_analysis(result, by_horizon, by_region, by_acquisition):
    available = result.loc[result.predicted_category.isin(CATEGORIES) & result.observed_category.isin(CATEGORIES)].copy()
    high_to_moderate = int(((available.observed_category == "high") & (available.predicted_category == "moderate")).sum())
    high_to_low = int(((available.observed_category == "high") & (available.predicted_category == "low")).sum())
    moderate_to_high = int(((available.observed_category == "moderate") & (available.predicted_category == "high")).sum())
    p50 = pd.to_numeric(available.p50_celsius, errors="coerce")
    p90 = pd.to_numeric(available.p90_celsius, errors="coerce")
    pred = pd.to_numeric(available.predicted_LST_Celsius, errors="coerce")
    actual = pd.to_numeric(available.actual_LST_Celsius, errors="coerce")
    near = (np.minimum(np.minimum(abs(pred-p50), abs(pred-p90)), np.minimum(abs(actual-p50), abs(actual-p90))) <= 1.0)
    misclassified = available.predicted_category.ne(available.observed_category)
    near_misclassified = near & misclassified.to_numpy()
    method_errors = available.assign(
        high_to_moderate=(available.observed_category.eq("high") & available.predicted_category.eq("moderate")),
        high_to_low=(available.observed_category.eq("high") & available.predicted_category.eq("low")),
        moderate_to_high=(available.observed_category.eq("moderate") & available.predicted_category.eq("high")),
        misclassified=misclassified,
    ).groupby("model_name", sort=True).agg(
        classified_records=("record_id", "size"),
        high_to_moderate=("high_to_moderate", "sum"),
        high_to_low=("high_to_low", "sum"),
        moderate_to_high=("moderate_to_high", "sum"),
        all_misclassifications=("misclassified", "sum"),
    ).reset_index()
    error_lines = [
        "# Heat-risk classification error analysis",
        "",
        "This retrospective analysis uses the frozen thresholds and the archived validation partition only. It is not final held-out-test performance and did not alter thresholds or models.",
        "",
        f"- Validation model-record rows: {len(result):,}; independently observed target acquisitions: {result.target_acquisition_time.nunique():,}.",
        f"- Classified rows: {len(available):,}; unavailable/no-data rows: {len(result)-len(available):,}.",
        f"- High observed → moderate predicted: {high_to_moderate:,}.",
        f"- High observed → low predicted: {high_to_low:,}.",
        f"- Moderate observed → high predicted: {moderate_to_high:,}.",
        f"- Misclassified records with either actual or predicted LST within 1°C of P50 or P90: {int(near_misclassified.sum()):,} of {int(misclassified.sum()):,} misclassifications.",
        "",
        "## High-category errors by method",
        "",
        _markdown_table(method_errors),
        "",
        "## By target season",
        "",
        _markdown_table(available.groupby(["model_name", "season", "observed_category", "predicted_category"], dropna=False).size().rename("records").reset_index()),
        "",
        "## Coverage by horizon and region",
        "",
        _markdown_table(by_horizon[["model_name", "forecast_horizon_hours", "records", "classified_records", "unavailable_records", "accuracy", "high_category_recall"]]),
        "",
        _markdown_table(by_region[["model_name", "region_name", "records", "classified_records", "unavailable_records", "accuracy", "high_category_recall"]]),
        "",
        "## Acquisition support and accuracy",
        "",
        _markdown_table(by_acquisition[["model_name", "target_acquisition_time_utc", "records", "classified_records", "accuracy", "high_category_recall"]]),
        "",
        "The evidence comprises repeated spatial cells and three forecast horizons for each target acquisition; these are not independent temporal observations. Acquisition-balanced metrics are reported separately. The current external validation window does not contain summer target acquisitions, and JJA thresholds are unavailable due insufficient historical acquisition support.",
    ]
    (REPORT_ROOT / "classification_error_analysis.md").write_text("\n".join(error_lines) + "\n", encoding="utf-8")


def _write_figures(confusion):
    import matplotlib.pyplot as plt

    figures = REPORT_ROOT / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    overall = confusion.loc[confusion.scope.eq("overall")]
    models = sorted(overall.model_name.dropna().unique())
    fig, axes = plt.subplots(2, 3, figsize=(12, 7), constrained_layout=True)
    for ax, model in zip(axes.flat, models):
        table = overall.loc[overall.model_name.eq(model)].pivot(index="observed_category", columns="predicted_category", values="count").reindex(index=CATEGORIES, columns=CATEGORIES, fill_value=0)
        ax.imshow(table.to_numpy(), cmap="Greens")
        ax.set_title(model.replace("_", " ").title())
        ax.set_xticks(range(3), CATEGORIES, rotation=20)
        ax.set_yticks(range(3), CATEGORIES)
        ax.set_xlabel("Predicted category")
        ax.set_ylabel("Observed category")
        for i in range(3):
            for j in range(3):
                ax.text(j, i, f"{int(table.iloc[i, j]):,}", ha="center", va="center", fontsize=8)
    fig.suptitle("Archived validation heat-risk confusion matrices")
    fig.savefig(figures / "confusion_matrix_by_method.png", dpi=160)
    plt.close(fig)
