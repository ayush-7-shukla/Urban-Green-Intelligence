"""Quality filtering, aligned historical tables, forecast datasets and reports."""
from __future__ import annotations

import json
import hashlib
import re
import time
from pathlib import Path

import pandas as pd

from src.config import load_config
from src.feature_engineering import build_forecasting_candidates, build_historical_monitoring
from src.preprocessing import clean_satellite
from src.weather import OpenMeteoClient

SEASONS = {12: "winter", 1: "winter", 2: "winter", 3: "spring", 4: "spring", 5: "spring",
           6: "summer", 7: "summer", 8: "summer", 9: "autumn", 10: "autumn", 11: "autumn"}


def _raw_files(folder: Path, year: int) -> list[Path]:
    start, end = pd.Timestamp(year=year, month=1, day=1), pd.Timestamp(year=year + 1, month=1, day=1)
    selected = []
    for path in folder.glob("*.csv"):
        match = re.search(r"_(\d{8})_(\d{8})\.csv$", path.name)
        if not match:
            continue
        batch_start, batch_end = (pd.to_datetime(value, format="%Y%m%d") for value in match.groups())
        if batch_start < end and batch_end > start:
            selected.append(path)
    return sorted(selected)


def _load_year(folder: Path, year: int, date_column: str) -> pd.DataFrame:
    paths = _raw_files(folder, year)
    if not paths:
        raise FileNotFoundError(f"No verified raw batches found for {year} under {folder}")
    pieces = []
    start, end = f"{year}-01-01", f"{year + 1}-01-01"
    for path in paths:
        frame = pd.read_csv(path, dtype={"grid_id": "string"})
        dates = pd.to_datetime(frame[date_column], errors="coerce", utc=True)
        frame = frame.loc[dates.ge(pd.Timestamp(start, tz="UTC")) & dates.lt(pd.Timestamp(end, tz="UTC"))].copy()
        if not frame.empty:
            pieces.append(frame)
    if not pieces:
        raise ValueError(f"Raw batches contain no {year} observations")
    return pd.concat(pieces, ignore_index=True)


def _decorate(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    date_col = pd.to_datetime(result["observation_date"], errors="coerce", utc=True)
    result["year"] = date_col.dt.year
    result["month"] = date_col.dt.month
    result["season"] = date_col.dt.month.map(SEASONS)
    return result


def _save_partition(frame: pd.DataFrame, folder: Path, stem: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(folder / f"{stem}.parquet", index=False)
    frame.to_csv(folder / f"{stem}.csv", index=False)


def clean_full_satellite_sources() -> dict:
    cfg = load_config()
    minimum = float(cfg["project"]["minimum_valid_fraction"])
    years = range(int(cfg["project"]["historical_start"][:4]),
                  int(cfg["project"]["historical_satellite_end_exclusive"][:4]))
    reports, all_missing = [], []
    datasets = {
        "sentinel2": (Path(cfg["paths"]["raw"]) / "sentinel2_v4", "observation_date", ["grid_id", "observation_date"]),
        "landsat": (Path(cfg["paths"]["raw"]) / "landsat_qa_audit", "observation_date", ["grid_id", "acquisition_time_utc"]),
    }
    for dataset, (raw_dir, date_col, key) in datasets.items():
        accepted_dir = Path(cfg["paths"]["processed"]) / dataset / "historical_by_year"
        rejected_dir = Path(cfg["paths"]["processed"]) / dataset / "rejected_by_year"
        for year in years:
            raw = _load_year(raw_dir, year, date_col)
            duplicate_rows = int(raw.duplicated(key, keep="first").sum())
            missing_counts = raw.isna().sum()
            accepted, rejected = clean_satellite(raw, minimum_valid_fraction=minimum, dataset=dataset)
            raw = raw.copy()
            raw["_accepted"] = raw.index.isin(accepted.index)
            raw["_reason"] = raw.index.map(rejected["rejection_reason"].to_dict()).astype("object")
            decorated = _decorate(raw)
            accepted = _decorate(accepted)
            rejected = _decorate(rejected)
            _save_partition(accepted, accepted_dir / f"year={year}", f"{dataset}_{year}_clean")
            _save_partition(rejected, rejected_dir / f"year={year}", f"{dataset}_{year}_rejected")
            all_missing.extend({"dataset": dataset, "year": year, "column": col, "missing_values": int(n)}
                               for col, n in missing_counts.items() if n)
            dates = pd.to_datetime(decorated[date_col], utc=True, errors="coerce")
            for (month, region), group in decorated.groupby(["month", "region_name"], dropna=False):
                accepted_group = group.loc[group["_accepted"]]
                reason_counts = group.loc[~group["_accepted"], "_reason"].fillna("unknown").value_counts()
                record = {
                    "dataset": dataset, "year": int(year), "month": int(month),
                    "season": SEASONS[int(month)], "region_name": region,
                    "raw_rows": len(group), "accepted_rows": int(group["_accepted"].sum()),
                    "rejected_rows": int((~group["_accepted"]).sum()),
                    "duplicate_key_rows": int(group.duplicated(key, keep="first").sum()),
                    "unique_acquisition_dates": int(dates.loc[group.index].dt.date.nunique()),
                    "unique_acquisition_timestamps": int(group["acquisition_time_utc"].nunique()) if dataset == "landsat" else pd.NA,
                }
                if dataset == "landsat":
                    for column in ("coverage_without_cloud_screens", "coverage_without_QA_PIXEL",
                                   "coverage_without_cloud_distance", "coverage_without_temperature_uncertainty",
                                   "coverage_without_terrain_occlusion"):
                        values = pd.to_numeric(group[column], errors="coerce")
                        record[f"{column}_mean"] = float(values.mean()) if values.notna().any() else pd.NA
                        record[f"{column}_ge_80pct"] = int(values.ge(minimum).sum())
                for reason, count in reason_counts.items():
                    record[f"rejected_{reason}"] = int(count)
                reports.append(record)
            # Keep an annual source-level count, independent of spatial row count.
            reports.append({"dataset": dataset, "year": int(year), "month": 0, "season": "all",
                            "region_name": "ALL_REGIONS", "raw_rows": len(raw),
                            "accepted_rows": len(accepted), "rejected_rows": len(rejected),
                            "duplicate_key_rows": duplicate_rows,
                            "unique_acquisition_dates": int(dates.dt.date.nunique()),
                            "first_acquisition_date": str(dates.min().date()) if dates.notna().any() else None,
                            "last_acquisition_date": str(dates.max().date()) if dates.notna().any() else None,
                            "unique_acquisition_timestamps": int(raw["acquisition_time_utc"].nunique()) if dataset == "landsat" else pd.NA})
            _write_json(Path(cfg["paths"]["reports"]) / "full_satellite_cleaning_progress.json", {
                "dataset": dataset, "year_complete": year, "years_complete_for_dataset": year-years.start+1,
                "updated_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
            })
    report_dir = Path(cfg["paths"]["reports"])
    report_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(reports).fillna(0).to_csv(report_dir / "full_satellite_quality_year_month_region.csv", index=False)
    pd.DataFrame(all_missing).to_csv(report_dir / "full_satellite_missing_values.csv", index=False)
    return {"quality_table": str(report_dir / "full_satellite_quality_year_month_region.csv"),
            "missing_value_table": str(report_dir / "full_satellite_missing_values.csv"),
            "years": [years.start, years.stop - 1], "minimum_valid_fraction": minimum}


def _load_clean_year(dataset: str, year: int) -> pd.DataFrame:
    path = Path("data/processed") / dataset / "historical_by_year" / f"year={year}" / f"{dataset}_{year}_clean.parquet"
    if not path.exists():
        return pd.DataFrame()
    # Read as a single Parquet file. Dataset discovery on a path under
    # ``year=...`` injects a Hive partition column and conflicts with the
    # identically named physical year column in these annual artifacts.
    import pyarrow.parquet as pq
    return pq.ParquetFile(path).read().to_pandas()


def _save_annual(frame: pd.DataFrame, dataset: str, year: int, stem: str) -> None:
    folder = Path("data/processed") / dataset / "by_year" / f"year={year}"
    _save_partition(frame, folder, f"{stem}_{year}")


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _integration_checkpoint(year: int) -> dict | None:
    marker = Path("checkpoints/full_history_integration") / f"{year}.json"
    if not marker.exists():
        return None
    try:
        value = json.loads(marker.read_text(encoding="utf-8"))
        for artifact in value["artifacts"]:
            path = Path(artifact["path"])
            if not path.is_file() or _file_sha256(path) != artifact["sha256"]:
                return None
        return value
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        return None


def _save_integration_checkpoint(year: int, year_report: dict) -> None:
    folders = [Path("data/processed/historical/by_year") / f"year={year}",
               Path("data/processed/forecasting/by_year") / f"year={year}",
               Path("data/processed/weather_forecast/by_year") / f"year={year}"]
    artifacts = [{"path": str(path), "sha256": _file_sha256(path)}
                 for folder in folders if folder.exists() for path in folder.iterdir() if path.is_file()]
    marker = Path("checkpoints/full_history_integration") / f"{year}.json"
    marker.parent.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({"year": year, "report": year_report, "artifacts": artifacts},
                                 indent=2, default=str), encoding="utf-8")


def integrate_historical_monitoring_and_forecasts() -> dict:
    cfg = load_config()
    project = cfg["project"]
    start_year = int(project["historical_start"][:4])
    end_year = int(project["historical_satellite_end_exclusive"][:4]) - 1
    weather = pd.read_parquet(Path(cfg["paths"]["processed"]) / "weather" / "historical_era5_2018_2026.parquet")
    elevation = pd.read_csv(Path(cfg["paths"]["raw"]) / "elevation" / "static_grid_v1.csv", dtype={"grid_id": "string"})
    report = {"monitoring": [], "forecasting": [], "forecast_weather": [],
              "forecast_region_month": [], "forecast_rejections": [],
              "forecast_leakage": [], "forecast_age": [], "integration_timing": []}
    for year in range(start_year, end_year + 1):
        cached = _integration_checkpoint(year)
        if cached is not None:
            for key, values in cached["report"].items():
                report[key].extend(values)
            continue
        integration_started_at = pd.Timestamp.now(tz="UTC")
        integration_started = time.perf_counter()
        year_report = {key: [] for key in report}
        landsat_targets = _load_clean_year("landsat", year)
        if landsat_targets.empty:
            continue
        sentinel_inputs = pd.concat([_load_clean_year("sentinel2", y)
                                     for y in range(max(start_year, year - 1), year + 1)], ignore_index=True)
        monitoring_weather = weather.loc[
            (weather["time"] >= pd.Timestamp(f"{year-1}-12-01T00:00:00Z"))
            & (weather["time"] < pd.Timestamp(f"{year+1}-01-01T00:00:00Z"))
        ] if year > start_year else weather.loc[weather["time"] < pd.Timestamp(f"{year+1}-01-01T00:00:00Z")]
        monitoring = build_historical_monitoring(landsat_targets, sentinel_inputs, elevation, monitoring_weather)
        monitoring["weather_use"] = "retrospective ERA5 context; not a forecast-time input"
        _save_annual(monitoring, "historical", year, "historical_monitoring")
        year_report["monitoring"].append({"year": year, "target_rows": len(landsat_targets),
                                     "monitoring_rows": len(monitoring),
                                     "independent_target_dates": int(landsat_targets["observation_date"].nunique()),
                                     "regions": int(monitoring["region_name"].nunique())})

        if year < 2024:
            year_report["integration_timing"].append({
                "year": year, "started_at_utc": integration_started_at.isoformat(),
                "completed_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
                "elapsed_seconds": time.perf_counter() - integration_started,
            })
            for key in report:
                report[key].extend(year_report[key])
            _save_integration_checkpoint(year, year_report)
            continue
        prior_landsat = pd.concat([_load_clean_year("landsat", y)
                                   for y in range(max(start_year, year - 1), year + 1)], ignore_index=True)
        forecast_weather = weather.loc[
            (weather["time"] >= (pd.Timestamp(f"{year}-01-01T00:00:00Z") - pd.Timedelta(days=15)))
            & (weather["time"] < pd.Timestamp(f"{year+1}-01-01T00:00:00Z"))
        ]
        client = OpenMeteoClient()
        candidates = build_forecasting_candidates(landsat_targets, prior_landsat, sentinel_inputs,
                                                  elevation, forecast_weather, client=client)
        candidates["target_year"] = year
        target_dates = pd.to_datetime(candidates["target_time"], utc=True)
        candidates["target_month"] = target_dates.dt.month
        candidates["target_season"] = target_dates.dt.month.map(SEASONS)
        _save_annual(candidates, "forecasting", year, "forecast_candidates")
        accepted = candidates.loc[candidates["quality_pass"]].copy()
        if accepted["LST_age_days"].isna().any() or not accepted["LST_age_days"].le(60).all():
            raise ValueError("Forecast accepted data has missing or >60-day LST age")
        _save_annual(accepted, "forecasting", year, "forecasting_60day_clean")
        baseline = accepted.loc[accepted["LST_age_days"].le(32)].copy()
        _save_annual(baseline, "forecasting", year, "forecasting_32day_clean")
        fallback = candidates.loc[candidates["rejection_reason"].eq("missing_or_stale_previous_LST")].copy()
        fallback["fallback_candidate"] = True
        if not fallback.empty:
            other_features = ["NDVI", "NDBI", "NDWI", "previous_7day_rainfall", "elevation_m",
                              "forecast_air_temperature", "forecast_solar_radiation",
                              "forecast_precipitation", "forecast_cloud_cover"]
            if fallback[other_features].isna().any().any() or fallback["target_LST_Celsius"].isna().any():
                raise ValueError("Fallback candidate contains missing non-LST predictors or target")
        _save_annual(fallback, "forecasting", year, "fallback_no_previous_lst_candidates")
        issue = pd.to_datetime(candidates["forecast_issue_time"], utc=True)
        leakage = {"year": year, "candidate_rows": len(candidates)}
        for column in ("sentinel_available_at", "previous_LST_available_at", "rainfall_data_available_at",
                       "weather_forecast_available_at"):
            available = pd.to_datetime(candidates[column], utc=True, errors="coerce")
            leakage[f"{column}_after_issue"] = int((available.notna() & available.gt(issue)).sum())
        target_times = pd.to_datetime(candidates["target_time"], utc=True)
        valid_times = pd.to_datetime(candidates["weather_forecast_valid_time"], utc=True, errors="coerce")
        acquisition_times = pd.to_datetime(candidates["previous_LST_observation_time"], utc=True, errors="coerce")
        s2_times = pd.to_datetime(candidates["sentinel_observation_time"], utc=True, errors="coerce")
        leakage["previous_LST_after_issue"] = int((acquisition_times.notna() & acquisition_times.gt(issue)).sum())
        leakage["sentinel_acquisition_after_issue"] = int((s2_times.notna() & s2_times.gt(issue)).sum())
        leakage["forecast_valid_after_target"] = int((valid_times.notna() & valid_times.gt(target_times)).sum())
        leakage["target_issue_horizon_mismatch"] = int((
            ((target_times - issue).dt.total_seconds() / 3600 - candidates["forecast_horizon_hours"]).abs() > 1e-9
        ).sum())
        rain_start = pd.to_datetime(candidates["rainfall_window_start_time"], utc=True, errors="coerce")
        rain_end = pd.to_datetime(candidates["rainfall_window_end_time"], utc=True, errors="coerce")
        leakage["invalid_rainfall_window"] = int((
            rain_start.notna() & (
                ((rain_end - rain_start) != pd.Timedelta(days=7))
                | (rain_end > issue - pd.Timedelta(hours=120))
            )
        ).sum())
        if any(value for name, value in leakage.items() if name != "year" and name != "candidate_rows"):
            raise ValueError(f"Forecast leakage audit failed for {year}: {leakage}")
        year_report["forecast_leakage"].append(leakage)
        for (month, season, region, horizon), group in candidates.groupby(
                ["target_month", "target_season", "region_name", "forecast_horizon_hours"], dropna=False):
            year_report["forecast_region_month"].append({
                "year": year, "month": int(month), "season": season, "region_name": region,
                "forecast_horizon_hours": int(horizon), "candidate_rows": len(group),
                "accepted_rows": int(group["quality_pass"].sum()),
                "accepted_unique_grid_ids": int(group.loc[group["quality_pass"], "grid_id"].nunique()),
                "independent_target_times": int(group["target_time"].nunique()),
            })
        reason_groups = (candidates.loc[~candidates["quality_pass"], "rejection_reason"]
                         .fillna("unknown").str.split(";").explode().value_counts())
        year_report["forecast_rejections"].extend({"year": year, "reason": reason, "rows": int(count)}
                                                   for reason, count in reason_groups.items())
        for (season, horizon), group in accepted.assign(
                target_season=pd.to_datetime(accepted["target_time"], utc=True).dt.month.map(SEASONS)
        ).groupby(["target_season", "forecast_horizon_hours"]):
            ages = pd.to_numeric(group["LST_age_days"], errors="coerce")
            year_report["forecast_age"].append({"year": year, "season": season,
                                                "forecast_horizon_hours": int(horizon),
                                                "records": len(group), "age_min_days": float(ages.min()),
                                                "age_median_days": float(ages.median()),
                                                "age_max_days": float(ages.max())})
        forecast_weather_rows = pd.DataFrame([row for rows in client.forecast_run_rows.values() for row in rows])
        if not forecast_weather_rows.empty:
            forecast_weather_rows["target_year"] = year
            _save_annual(forecast_weather_rows, "weather_forecast", year, "ecmwf_ifs_single_run_weather")
        year_report["forecast_weather"].append({"year": year, "rows": len(forecast_weather_rows),
                                                  "unique_runs": int(forecast_weather_rows["weather_forecast_initialization_time"].nunique()) if not forecast_weather_rows.empty else 0,
                                                  "regions": int(forecast_weather_rows["weather_location_latitude"].nunique()) if not forecast_weather_rows.empty else 0,
                                                  "open_meteo_cache_misses": client.cache_misses})
        horizon = candidates.groupby("forecast_horizon_hours").agg(
            candidate_rows=("grid_id", "size"), accepted_rows=("quality_pass", "sum"),
            independent_target_times=("target_time", "nunique"), regions=("region_name", "nunique")
        ).reset_index()
        year_report["forecasting"].extend({"year": year, **row} for row in horizon.to_dict("records"))
        year_report["integration_timing"].append({
            "year": year, "started_at_utc": integration_started_at.isoformat(),
            "completed_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
            "elapsed_seconds": time.perf_counter() - integration_started,
        })
        for key in report:
            report[key].extend(year_report[key])
        _save_integration_checkpoint(year, year_report)
        _write_json(Path(cfg["paths"]["reports"]) / "full_dataset_integration_progress.json", {
            "year_complete": year, "monitoring_years_complete": len(report["monitoring"]),
            "forecast_horizon_summaries_written": sum(item["year"] == year for item in report["forecasting"]),
            "updated_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        })
    report_dir = Path(cfg["paths"]["reports"])
    pd.DataFrame(report["monitoring"]).to_csv(report_dir / "historical_monitoring_year_summary.csv", index=False)
    pd.DataFrame(report["forecasting"]).to_csv(report_dir / "forecasting_year_horizon_summary.csv", index=False)
    pd.DataFrame(report["forecast_region_month"]).to_csv(report_dir / "forecasting_year_month_season_region_horizon.csv", index=False)
    pd.DataFrame(report["forecast_rejections"]).to_csv(report_dir / "forecasting_rejection_reasons_year.csv", index=False)
    pd.DataFrame(report["forecast_leakage"]).to_csv(report_dir / "forecasting_leakage_checks_year.csv", index=False)
    pd.DataFrame(report["forecast_age"]).to_csv(report_dir / "forecasting_LST_age_year_season_horizon.csv", index=False)
    pd.DataFrame(report["forecast_weather"]).to_csv(report_dir / "forecast_weather_year_summary.csv", index=False)
    _write_json(report_dir / "full_dataset_integration_summary.json", report)
    return report


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")
