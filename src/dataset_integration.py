"""Construct separate historical monitoring and leakage-checked forecast tables."""
from __future__ import annotations

import json
import os
from pathlib import Path

# Keep Matplotlib's generated cache in this project workspace rather than a protected
# global user directory; this module also imports in command-line status mode.
os.environ.setdefault("MPLCONFIGDIR", str((Path(__file__).resolve().parents[1] / ".cache" / "matplotlib")))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src.config import load_config
from src.feature_engineering import build_forecasting_candidates, build_historical_monitoring
from src.preprocessing import load_batches
from src.quality_control import validate_weather_values
from src.weather import OpenMeteoClient


def _save(frame: pd.DataFrame, stem: str, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    frame.to_csv(output_dir / f"{stem}.csv", index=False)
    frame.to_parquet(output_dir / f"{stem}.parquet", index=False)


def _pilot_window(frame: pd.DataFrame, date_col: str, start: str, end_exclusive: str) -> pd.DataFrame:
    dates = pd.to_datetime(frame[date_col], errors="coerce", utc=True)
    start_ts, end_ts = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end_exclusive, tz="UTC")
    return frame.loc[dates.ge(start_ts) & dates.lt(end_ts)].copy()


def prepare_pilot_datasets() -> dict:
    cfg = load_config()
    project = cfg["project"]
    raw = Path(cfg["paths"]["raw"])
    processed = Path(cfg["paths"]["processed"])
    s2_all = pd.read_parquet(processed / "sentinel2/pilot_with_lookback_clean.parquet")
    lst_all = pd.read_parquet(processed / "landsat/pilot_with_lookback_clean.parquet")
    weather = pd.read_parquet(raw / f"weather/historical_weather_{cfg['weather']['historical_model']}_pilot.parquet")
    elevation_path = raw / "elevation/static_grid_v1.csv"
    elevation = pd.read_csv(elevation_path, dtype={"grid_id": "string"})
    if len(elevation) != 2400 or elevation["grid_id"].astype(str).nunique() != 2400:
        raise ValueError("Elevation extraction did not return exactly 2,400 unique grid cells")
    if elevation["valid_fraction"].isna().any() or elevation["valid_fraction"].lt(0.8).any():
        raise ValueError("Elevation coverage is missing or below the project minimum")
    validate_weather_values(weather)

    s2_pilot = _pilot_window(s2_all, "observation_date", project["pilot_start"], project["pilot_end_exclusive"])
    lst_pilot = _pilot_window(lst_all, "observation_date", project["pilot_start"], project["pilot_end_exclusive"])
    monitoring = build_historical_monitoring(lst_pilot, s2_all, elevation, weather)
    monitoring["weather_use"] = "retrospective ERA5 context; not a forecast-time input"
    _save(monitoring, "historical_monitoring_pilot", processed / "historical")

    # Target labels are actual valid Landsat observations. Input histories retain the
    # January-March lookback so early April rows can use preceding satellite data.
    candidates = build_forecasting_candidates(lst_pilot, lst_all, s2_all, elevation, weather,
                                               client=OpenMeteoClient())
    _save(candidates, "forecast_candidates_pilot", processed / "forecasting")
    cleaned = candidates.loc[candidates["quality_pass"]].copy()
    rejected = candidates.loc[~candidates["quality_pass"]].copy()
    _save(cleaned, "forecasting_pilot_clean", processed / "forecasting")
    _save(rejected, "forecasting_pilot_rejected", processed / "forecasting")

    horizon_report = (candidates.groupby("forecast_horizon_hours", dropna=False)
                      .agg(candidate_rows=("grid_id", "size"), accepted_rows=("quality_pass", "sum"),
                           target_dates=("target_time", "nunique"), regions=("region_name", "nunique"))
                      .reset_index())
    region_report = (candidates.groupby(["region_name", "forecast_horizon_hours"], dropna=False)
                     .agg(candidate_rows=("grid_id", "size"), accepted_rows=("quality_pass", "sum"),
                          independent_target_times=("target_time", "nunique"))
                     .reset_index())
    reason_report = (rejected["rejection_reason"].fillna("unknown").str.split(";").explode()
                     .value_counts().rename_axis("reason").reset_index(name="rows"))
    report = {
        "pilot_start_inclusive": project["pilot_start"],
        "pilot_end_exclusive": project["pilot_end_exclusive"],
        "satellite_lookback_start": project["satellite_lookback_start"],
        "sentinel2_pilot_rows": len(s2_pilot),
        "landsat_pilot_rows": len(lst_pilot),
        "historical_monitoring_rows": len(monitoring),
        "forecast_candidate_rows": len(candidates),
        "forecast_accepted_rows": len(cleaned),
        "forecast_rejected_rows": len(rejected),
        "weather_rows": len(weather),
        "weather_model": cfg["weather"]["historical_model"],
        "weather_effective_grid_points": int(weather[["weather_grid_latitude", "weather_grid_longitude"]].drop_duplicates().shape[0]),
        "independent_landsat_target_times": int(lst_pilot["acquisition_time_utc"].nunique()),
        "pilot_readiness_note": (
            f"Pipeline validation only: the pilot has {lst_pilot['acquisition_time_utc'].nunique()} unique Landsat target acquisition times, "
            "too few to assess temporal generalization. Do not train a model from this pilot."
        ),
        "forecast_by_horizon": horizon_report.to_dict("records"),
        "forecast_by_region_horizon": region_report.to_dict("records"),
        "rejection_reasons": reason_report.to_dict("records"),
        "forecast_feature_schema": list(cleaned.columns),
    }
    reports = Path(cfg["paths"]["reports"])
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "pilot_quality_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (reports / "pilot_quality_report.md").write_text(_render_report(report), encoding="utf-8")
    _plot_pilot(s2_all, lst_all, reports)
    return report


def _render_report(report: dict) -> str:
    lines = ["# Pilot data quality report", "", f"Pilot period: {report['pilot_start_inclusive']} through (exclusive) {report['pilot_end_exclusive']}.",
             "", "## Collection totals", "", "| Dataset | Rows |", "|---|---:|",
             f"| Sentinel-2 target-period rows | {report['sentinel2_pilot_rows']} |",
             f"| Landsat target-period rows | {report['landsat_pilot_rows']} |",
             f"| Historical monitoring rows | {report['historical_monitoring_rows']} |",
             f"| Forecast candidates | {report['forecast_candidate_rows']} |",
             f"| Forecast accepted | {report['forecast_accepted_rows']} |",
             f"| Forecast rejected | {report['forecast_rejected_rows']} |",
             f"| Historical weather rows | {report['weather_rows']} |",
             "", f"Historical weather model: `{report['weather_model']}`. Effective distinct model grid points: {report['weather_effective_grid_points']}.",
             f"Independent target acquisition times: {report['independent_landsat_target_times']}.",
             f"Pilot readiness: {report['pilot_readiness_note']}", "", "## Forecast retention", "",
             "| Horizon (hours) | Candidate rows | Accepted rows | Target times | Regions |", "|---:|---:|---:|---:|---:|"]
    for item in report["forecast_by_horizon"]:
        lines.append(f"| {item['forecast_horizon_hours']} | {item['candidate_rows']} | {item['accepted_rows']} | {item['target_dates']} | {item['regions']} |")
    lines += ["", "## Forecast retention by region", "", "| Region | Horizon (hours) | Candidate rows | Accepted rows | Target times |", "|---|---:|---:|---:|---:|"]
    for item in report["forecast_by_region_horizon"]:
        lines.append(f"| {item['region_name']} | {item['forecast_horizon_hours']} | {item['candidate_rows']} | {item['accepted_rows']} | {item['independent_target_times']} |")
    lines += ["", "## Rejection reasons", "", "| Reason | Rows |", "|---|---:|"]
    lines += [f"| {item['reason']} | {item['rows']} |" for item in report["rejection_reasons"]]
    lines += ["", "Forecast targets are actual valid Landsat observations. ERA5 history is retrospective context; only archived ECMWF individual runs are used for forecast weather inputs. Weather values are shared across cells on the same coarse model grid.", ""]
    return "\n".join(lines)


def _plot_pilot(sentinel: pd.DataFrame, landsat: pd.DataFrame, output_dir: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(12, 4))
    for column in ("NDVI", "NDBI", "NDWI"):
        if column in sentinel:
            pd.to_numeric(sentinel[column], errors="coerce").dropna().hist(ax=axes[0], bins=35, alpha=0.5, label=column)
    axes[0].set_title("Sentinel-2 pilot indices")
    axes[0].set_xlabel("Index value")
    axes[0].legend()
    if "LST_Celsius" in landsat:
        pd.to_numeric(landsat["LST_Celsius"], errors="coerce").dropna().hist(ax=axes[1], bins=35, color="tomato")
    axes[1].set_title("Landsat pilot LST")
    axes[1].set_xlabel("°C")
    fig.tight_layout()
    fig.savefig(output_dir / "pilot_feature_distributions.png", dpi=150)
    plt.close(fig)
