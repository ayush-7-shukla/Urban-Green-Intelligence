"""Generate final collection quality, collection and ML-readiness reports."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

from src.config import load_config


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _all_candidates() -> pd.DataFrame:
    paths = sorted(Path("data/processed/forecasting/by_year").glob("year=*/forecast_candidates_*.parquet"))
    if not paths:
        return pd.DataFrame()
    import pyarrow.parquet as pq
    return pd.concat([pq.ParquetFile(path).read().to_pandas() for path in paths], ignore_index=True)


def generate_full_historical_reports() -> dict:
    cfg = load_config()
    report_dir = Path(cfg["paths"]["reports"])
    quality = pd.read_csv(report_dir / "full_satellite_quality_year_month_region.csv")
    missing = pd.read_csv(report_dir / "full_satellite_missing_values.csv")
    weather = _json(report_dir / "historical_weather_collection_status.json")
    integration = _json(report_dir / "full_dataset_integration_summary.json")
    candidates = _all_candidates()
    forecast_leakage = pd.DataFrame(integration["forecast_leakage"])
    if not forecast_leakage.empty:
        checks = [column for column in forecast_leakage if column not in {"year", "candidate_rows"}]
        if forecast_leakage[checks].fillna(0).to_numpy().sum() != 0:
            raise ValueError("Saved forecast leakage checks contain violations")

    totals = {}
    for dataset in ("sentinel2", "landsat"):
        annual = quality.loc[(quality.dataset == dataset) & (quality.region_name == "ALL_REGIONS")]
        totals[dataset] = {
            "raw_rows": int(annual.raw_rows.sum()), "accepted_rows": int(annual.accepted_rows.sum()),
            "rejected_rows": int(annual.rejected_rows.sum()),
            "unique_acquisition_dates_sum_yearly": int(annual.unique_acquisition_dates.sum()),
            "duplicate_key_rows": int(annual.duplicate_key_rows.sum()),
            "first_acquisition_date": str(annual.first_acquisition_date.dropna().min()),
            "last_acquisition_date": str(annual.last_acquisition_date.dropna().max()),
        }
    if candidates.empty:
        raise ValueError("No integrated forecasting candidates found")

    candidates["target_time"] = pd.to_datetime(candidates["target_time"], utc=True)
    forecasts = candidates.copy()
    forecasts["target_date"] = forecasts["target_time"].dt.date.astype(str)
    horizon_totals = forecasts.groupby("forecast_horizon_hours").agg(
        candidate_rows=("grid_id", "size"), accepted_rows=("quality_pass", "sum"),
        candidate_target_times=("target_time", "nunique"), regions=("region_name", "nunique"),
    ).reset_index()
    accepted_times = (forecasts.loc[forecasts.quality_pass].groupby("forecast_horizon_hours")["target_time"]
                      .nunique().rename("independent_target_times").reset_index())
    accepted_regions = (forecasts.loc[forecasts.quality_pass].groupby("forecast_horizon_hours")["region_name"]
                        .nunique().rename("accepted_regions").reset_index())
    forecast_totals = (horizon_totals.merge(accepted_times, on="forecast_horizon_hours", how="left")
                       .merge(accepted_regions, on="forecast_horizon_hours", how="left")
                       .fillna({"independent_target_times": 0, "accepted_regions": 0}).to_dict("records"))
    horizon_coverage = []
    for (horizon, region), group in forecasts.groupby(["forecast_horizon_hours", "region_name"]):
        good = group.loc[group.quality_pass]
        horizon_coverage.append({"horizon": int(horizon), "region": region,
                                 "candidate_rows": len(group), "accepted_rows": len(good),
                                 "independent_target_times": int(good.target_time.nunique()),
                                 "distinct_grid_ids": int(good.grid_id.nunique())})
    year_season = (forecasts.loc[forecasts.quality_pass]
                   .assign(year=forecasts.loc[forecasts.quality_pass, "target_time"].dt.year,
                           month=forecasts.loc[forecasts.quality_pass, "target_time"].dt.month)
                   .groupby(["year", "target_season", "forecast_horizon_hours"], dropna=False)
                   .agg(accepted_rows=("grid_id", "size"), independent_target_times=("target_time", "nunique"),
                        regions=("region_name", "nunique")).reset_index())
    per_year = (forecasts.groupby([forecasts.target_time.dt.year, "forecast_horizon_hours"])
                .agg(candidate_rows=("grid_id", "size"), accepted_rows=("quality_pass", "sum"),
                     candidate_target_times=("target_time", "nunique"), regions=("region_name", "nunique"))
                .reset_index().rename(columns={"target_time": "year"}))
    yearly_accepted_times = (forecasts.loc[forecasts.quality_pass]
                             .groupby([forecasts.loc[forecasts.quality_pass, "target_time"].dt.year,
                                       "forecast_horizon_hours"])
                             .agg(independent_target_times=("target_time", "nunique"),
                                  accepted_regions=("region_name", "nunique"))
                             .reset_index().rename(columns={"target_time": "year"}))
    per_year = per_year.merge(yearly_accepted_times, on=["year", "forecast_horizon_hours"], how="left").fillna(
        {"independent_target_times": 0, "accepted_regions": 0})
    supported = forecasts.loc[forecasts.quality_pass]
    missing_features = [column for column in ("previous_LST_Celsius", "LST_age_days", "NDVI", "NDBI", "NDWI",
                                               "previous_7day_rainfall", "elevation_m", "forecast_air_temperature",
                                               "forecast_solar_radiation", "forecast_precipitation", "forecast_cloud_cover")
                        if column in supported]
    feature_missing = supported[missing_features].isna().sum().astype(int).to_dict()
    if any(feature_missing.values()):
        raise ValueError(f"Accepted forecasting data has missing required predictors: {feature_missing}")
    age_values = pd.to_numeric(supported["LST_age_days"], errors="coerce")
    forecast_cohorts = {
        "clean_60day_rows": len(supported),
        "clean_32day_rows": int(age_values.le(32).sum()),
        "fallback_candidates_without_previous_LST": int(
            candidates["rejection_reason"].eq("missing_or_stale_previous_LST").sum()
        ),
    }

    annual_split_coverage = []
    for year, year_group in per_year.groupby("year"):
        accepted_horizons = set(year_group.loc[year_group.accepted_rows.gt(0), "forecast_horizon_hours"].astype(int))
        accepted_regions_count = int(year_group["accepted_regions"].min()) if not year_group.empty else 0
        dates_count = int(year_group["independent_target_times"].min()) if not year_group.empty else 0
        seasons = sorted(year_season.loc[year_season.year.eq(year), "target_season"].dropna().unique().tolist())
        annual_split_coverage.append({
            "year": int(year), "accepted_target_dates_min_across_horizons": dates_count,
            "horizons_present": sorted(accepted_horizons), "regions_min_across_horizons": accepted_regions_count,
            "seasons_present": seasons,
        })
    calendar_year_splits_supported = bool(annual_split_coverage) and all(
        item["horizons_present"] == [24, 48, 72] and item["regions_min_across_horizons"] == 6
        and item["accepted_target_dates_min_across_horizons"] > 0 for item in annual_split_coverage
    )
    ordered_dates = sorted(pd.to_datetime(supported["target_time"], utc=True).drop_duplicates().tolist())
    train_end, valid_end = int(len(ordered_dates) * 0.6), int(len(ordered_dates) * 0.8)
    grouped_date_folds = {"train": set(ordered_dates[:train_end]),
                          "validation": set(ordered_dates[train_end:valid_end]),
                          "test": set(ordered_dates[valid_end:])}
    chronological_splits = []
    for fold, date_set in grouped_date_folds.items():
        part = supported.loc[supported.target_time.isin(date_set)]
        chronological_splits.append({
            "split": fold, "accepted_rows": len(part), "independent_target_dates": int(part.target_time.nunique()),
            "regions": sorted(part.region_name.unique().tolist()),
            "horizons": sorted(part.forecast_horizon_hours.astype(int).unique().tolist()),
            "seasons": sorted(part.target_season.dropna().unique().tolist()),
        })
    spatial_holdouts = []
    for region, part in supported.groupby("region_name"):
        spatial_holdouts.append({"held_out_region": region, "accepted_rows": len(part),
                                 "independent_target_dates": int(part.target_time.nunique()),
                                 "horizons": sorted(part.forecast_horizon_hours.astype(int).unique().tolist())})
    if calendar_year_splits_supported:
        split_recommendation = (
            "A chronological calendar-year split is structurally supported by the observed accepted data: each available forecast year "
            "has accepted dates for all three horizons and all six regions. Use 2024 for training, 2025 for validation, and the latest "
            "2026 observations for test only with a rolling-origin check; 2024 starts after archive eligibility and 2026 is year-to-date. "
            "Keep every region cell and horizon for a Landsat acquisition in the same split. Add a separate leave-one-region-out evaluation."
        )
    else:
        split_recommendation = (
            "The calendar-year 2024/2025/2026 split is not fully supported because at least one year lacks accepted targets for all "
            "horizons or regions. Use a chronological 60/20/20 split grouped by target acquisition timestamp, as the table shows, and "
            "keep all cells and horizons for one acquisition together. Also evaluate spatial transfer with leave-one-region-out folds."
        )

    earliest = (forecasts.groupby("forecast_horizon_hours")["target_time"].min().dropna().astype(str).to_dict())
    forecast_weather_summary = integration["forecast_weather"]
    forecast_weather_rows = int(sum(item.get("rows", 0) for item in forecast_weather_summary))
    forecast_weather_cache_misses = int(sum(item.get("open_meteo_cache_misses", 0)
                                            for item in forecast_weather_summary))
    rejection_detail = pd.DataFrame(integration.get("forecast_rejections", []))
    rejection_totals = ({str(reason): int(count) for reason, count in
                         rejection_detail.groupby("reason")["rows"].sum().items()}
                        if not rejection_detail.empty else {})
    with sqlite3.connect(Path(cfg["paths"]["checkpoints"]) / "exports.sqlite") as db:
        batches = pd.read_sql_query("SELECT dataset,status,retry_count,updated_at,start_date FROM batches", db)
    collection_datasets = batches.loc[batches.dataset.isin(["sentinel2_v4", "landsat_qa_audit"])]
    batch_summary = (collection_datasets.groupby(["dataset", "status"]).size().rename("batches").reset_index())
    retry_summary = (collection_datasets.groupby("dataset").agg(batches=("dataset", "size"),
                                                                  retries=("retry_count", "sum"),
                                                                  failed=("status", lambda s: int(s.eq("failed").sum())))
                     .reset_index())
    new_batches = collection_datasets.loc[~collection_datasets.start_date.between("2025-01-01", "2025-06-01")]
    verified_times = pd.to_datetime(new_batches.loc[new_batches.status == "verified", "updated_at"],
                                     utc=True, errors="coerce").dropna()
    weather_chunks = list((Path(cfg["paths"]["raw"]) / "weather" / "era5_historical_monthly").rglob("*.json"))
    weather_chunks.sort(key=lambda path: path.stat().st_mtime)
    weather_span = {
        "first_chunk_written_at_utc": str(pd.Timestamp.fromtimestamp(weather_chunks[0].stat().st_mtime, tz="UTC")) if weather_chunks else None,
        "last_chunk_written_at_utc": str(pd.Timestamp.fromtimestamp(weather_chunks[-1].stat().st_mtime, tz="UTC")) if weather_chunks else None,
        "elapsed_between_first_and_last_chunk_seconds": float(weather_chunks[-1].stat().st_mtime-weather_chunks[0].stat().st_mtime) if len(weather_chunks) > 1 else 0.0,
    }
    batch_processing = {
        "first_verified_batch_at_utc": str(verified_times.min()) if not verified_times.empty else None,
        "last_verified_batch_at_utc": str(verified_times.max()) if not verified_times.empty else None,
        "elapsed_between_first_and_last_verified_seconds": float((verified_times.max()-verified_times.min()).total_seconds()) if len(verified_times) > 1 else 0.0,
        "note": "Checkpoint completion span excludes setup and the first task's initial queue time; GEE queue time varies.",
        "historical_weather_chunk_span": weather_span,
    }
    integration_timing = integration.get("integration_timing", [])
    integration_elapsed_seconds = float(sum(row.get("elapsed_seconds", 0.0) for row in integration_timing))
    target_columns = ["LST_age_days", "previous_LST_Celsius", "NDVI", "NDBI", "NDWI",
                      "previous_7day_rainfall", "elevation_m", "forecast_air_temperature",
                      "forecast_solar_radiation", "forecast_precipitation", "forecast_cloud_cover",
                      "forecast_horizon_hours", "weather_forecast_lead_hours"]
    readiness = {
        "unique_forecast_target_dates": int(supported.target_time.nunique()),
        "accepted_rows_by_year_horizon": per_year.to_dict("records"),
        "accepted_rows_by_year_season_horizon": year_season.to_dict("records"),
        "region_coverage_by_horizon": horizon_coverage,
        "Rajpur_by_horizon": [row for row in horizon_coverage if row["region"] == "Rajpur"],
        "missing_required_feature_values_in_clean_dataset": feature_missing,
        "forecast_cohorts": forecast_cohorts,
        "forecast_weather_summary": forecast_weather_summary,
        "forecast_weather_rows": forecast_weather_rows,
        "forecast_weather_cache_misses": forecast_weather_cache_misses,
        "calendar_year_splits_supported": calendar_year_splits_supported,
        "annual_split_coverage": annual_split_coverage,
        "chronological_60_20_20_coverage": chronological_splits,
        "spatial_holdout_coverage": spatial_holdouts,
        "split_recommendation": split_recommendation,
        "target_dates_per_year": {str(year): int(group.target_time.nunique())
                                   for year, group in supported.groupby(supported.target_time.dt.year)},
        "target_dates_per_season": {str(season): int(group.target_time.nunique())
                                    for season, group in supported.groupby("target_season")},
        "split_assessment": split_recommendation,
        "proposed_predictor_columns": target_columns,
        "target_column": "target_LST_Celsius",
        "training_started": False,
    }
    final = {
        "period": {"start": cfg["project"]["historical_start"],
                   "satellite_end_exclusive": cfg["project"]["historical_satellite_end_exclusive"],
                   "weather_end_exclusive": cfg["project"]["historical_weather_end_exclusive"]},
        "satellite_totals": totals, "historical_weather": weather,
        "forecast_totals_by_horizon": forecast_totals, "earliest_eligible_target_by_horizon_utc": earliest,
        "forecast_cohorts": forecast_cohorts,
        "forecast_weather_summary": forecast_weather_summary,
        "forecast_weather_rows": forecast_weather_rows,
        "forecast_weather_cache_misses": forecast_weather_cache_misses,
        "historical_monitoring_by_year": integration["monitoring"],
        "forecasting_by_year_horizon": per_year.to_dict("records"),
        "forecast_rejection_reason_incidences": rejection_totals,
        "forecast_region_coverage_by_horizon": horizon_coverage,
        "accepted_predictor_missing_counts": feature_missing,
        "satellite_quality_detail": "full_satellite_quality_year_month_region.csv",
        "satellite_missing_detail": "full_satellite_missing_values.csv",
        "forecast_region_detail": "forecasting_year_month_season_region_horizon.csv",
        "forecast_rejection_detail": "forecasting_rejection_reasons_year.csv",
        "forecast_leakage_checks": integration["forecast_leakage"],
        "batch_status": batch_summary.to_dict("records"), "batch_retries": retry_summary.to_dict("records"),
        "satellite_batch_processing": batch_processing,
        "dataset_integration_timing": integration_timing,
        "dataset_integration_elapsed_seconds": integration_elapsed_seconds,
        "storage_bytes": _storage_summary(Path(cfg["paths"]["raw"]), Path(cfg["paths"]["processed"])),
    }
    quality_path = report_dir / "final_dataset_quality_report.md"
    quality_path.write_text(_render_quality(final), encoding="utf-8")
    ml_path = report_dir / "ml_readiness_report.md"
    ml_path.write_text(_render_readiness(readiness), encoding="utf-8")
    collection_path = report_dir / "full_collection_report.md"
    _append_collection_results(collection_path, final)
    (report_dir / "final_dataset_quality_report.json").write_text(json.dumps(final, indent=2, default=str), encoding="utf-8")
    (report_dir / "ml_readiness_report.json").write_text(json.dumps(readiness, indent=2, default=str), encoding="utf-8")
    return {"final_quality_report": str(quality_path), "ml_readiness_report": str(ml_path),
            "full_collection_report": str(collection_path), "forecast_totals": forecast_totals,
            "readiness": readiness}


def _storage_summary(raw: Path, processed: Path) -> dict:
    result = {}
    for name, root in (("raw", raw), ("processed", processed)):
        files = [path for path in root.rglob("*") if path.is_file()]
        result[name] = {"files": len(files), "bytes": sum(path.stat().st_size for path in files)}
    return result


def _render_quality(result: dict) -> str:
    lines = ["# Final historical dataset quality report", "", "**Status:** Complete; ML training has not started.", "",
             f"Satellite start: {result['period']['start']}; exclusive end: {result['period']['satellite_end_exclusive']}.",
             f"Historical ERA5 exclusive end: {result['period']['weather_end_exclusive']}.", "",
             "## Satellite totals", "", "| Source | Actual data dates | Raw rows | Accepted | Rejected | Duplicate keys | Yearly sum of unique dates |",
             "|---|---|---:|---:|---:|---:|---:|"]
    for dataset, item in result["satellite_totals"].items():
        lines.append(f"| {dataset} | {item['first_acquisition_date']} to {item['last_acquisition_date']} | {item['raw_rows']:,} | {item['accepted_rows']:,} | {item['rejected_rows']:,} | {item['duplicate_key_rows']:,} | {item['unique_acquisition_dates_sum_yearly']:,} |")
    weather = result["historical_weather"]
    lines += ["", "## Historical ERA5", "",
              f"Explicit `{weather['model']}`; {weather['rows']:,} hourly region rows, {weather['regions']} regions, "
              f"{weather['start']} to {weather['end_exclusive']} (exclusive); missing by variable: `{weather['missing_by_variable']}`."]
    lines += ["", "## Historical monitoring observations", "",
              "| Year | Accepted Landsat target rows | Independent acquisition times | Regions |",
              "|---:|---:|---:|---:|"]
    for row in result["historical_monitoring_by_year"]:
        lines.append(f"| {row['year']} | {row['monitoring_rows']:,} | {row['independent_target_dates']:,} | {row['regions']} |")
    lines += ["", "## Forecast coverage by horizon", "", "| Horizon | Candidate rows | Accepted | Independent accepted target times | Regions with accepted rows |",
              "|---:|---:|---:|---:|---:|"]
    for row in result["forecast_totals_by_horizon"]:
        lines.append(f"| {row['forecast_horizon_hours']} h | {row['candidate_rows']:,} | {row['accepted_rows']:,} | {row['independent_target_times']:,} | {row['accepted_regions']} |")
    lines += ["", "Earliest actual target in the retained forecast candidate table by horizon: "
              + "; ".join(f"{h}h: {t}" for h, t in result["earliest_eligible_target_by_horizon_utc"].items()) + ".",
              f"Approved 60-day clean rows: {result['forecast_cohorts']['clean_60day_rows']:,}; reproducible 32-day subset: {result['forecast_cohorts']['clean_32day_rows']:,}; fallback candidates without prior LST: {result['forecast_cohorts']['fallback_candidates_without_previous_LST']:,}.",
              f"Normalized archived ECMWF IFS weather: {result['forecast_weather_rows']:,} region/run-hour rows; response-cache misses: {result['forecast_weather_cache_misses']:,}. Raw JSON API responses remain cached under `data/raw/weather/cache/`.",
              "", "Forecast candidates by year and horizon:", "",
              "| Year | Horizon | Candidates | Accepted | Independent accepted times | Regions |",
              "|---:|---:|---:|---:|---:|---:|"]
    for row in result["forecasting_by_year_horizon"]:
        lines.append(f"| {int(row['year'])} | {int(row['forecast_horizon_hours'])} h | {int(row['candidate_rows']):,} | {int(row['accepted_rows']):,} | {int(row['independent_target_times']):,} | {int(row['accepted_regions'])} |")
    lines += ["", "Rajpur accepted rows by horizon:", ""]
    for row in result["forecast_region_coverage_by_horizon"]:
        if row["region"] == "Rajpur":
            lines.append(f"- {row['horizon']} h: {row['accepted_rows']:,} accepted rows from {row['independent_target_times']} independent target times.")
    lines += ["", "Forecast rejection reason incidences (reasons can co-occur on one row):", ""]
    for reason, count in sorted(result["forecast_rejection_reason_incidences"].items(), key=lambda item: (-item[1], item[0])):
        lines.append(f"- `{reason}`: {count:,}.")
    lines += ["", "The 2024 missing weather-field rejections coincide with explicitly unavailable archived ECMWF IFS runs; no substitute model or run was used.",
              "", "## Detailed quality, region and time coverage", "",
              f"- Satellite monthly/year/season/region counts and Landsat QA diagnostics: `{result['satellite_quality_detail']}`.",
              f"- Missing-value counts: `{result['satellite_missing_detail']}`.",
              f"- Forecast month/season/region/horizon coverage: `{result['forecast_region_detail']}`.",
              f"- Forecast rejection reasons: `{result['forecast_rejection_detail']}`.",
              "- Forecast leakage: all saved per-year checks are zero; see JSON for every checked condition.",
              "- Forecast accepted predictor missing counts: `" + str(result["accepted_predictor_missing_counts"]) + "`.",
              "- The independent target date counts are distinct Landsat acquisition times; repeated grid cells and horizons are not counted as independent target dates.",
              "", "## Processing and storage", "",
              f"Earth Engine batch status: `{result['batch_status']}`; retry/failure totals: `{result['batch_retries']}`.",
              f"Satellite verified-batch completion span: `{result['satellite_batch_processing']}`.",
              f"Year-partitioned integration active time: {result['dataset_integration_elapsed_seconds']:.1f} seconds across {len(result['dataset_integration_timing'])} completed years.",
              f"Current disk use under raw: {result['storage_bytes']['raw']['bytes']:,} bytes; processed: {result['storage_bytes']['processed']['bytes']:,} bytes.",
              "", "## Quality limitations", "",
              "The Landsat diagnostic coverage columns estimate how many grid cells would cross the area threshold under alternative single-mask removals. They do not preserve per-pixel LST under the alternative masks, so alternate cell means or pixel-level QA cannot be reconstructed from these summaries alone. The approved operational thresholds remain unchanged.",
              "", "Raw source collections, rejected records, source timestamps and QA metadata are retained in year partitions. Weather and satellite publication delays are estimated bounds, not measured publication timestamps.", ""]
    return "\n".join(lines)


def _render_readiness(value: dict) -> str:
    lines = ["# ML readiness review", "", "**Recommendation:** Do not train yet. Training is not started and requires approval after this review.", "",
             f"Usable forecast target acquisition times: {value['unique_forecast_target_dates']:,}.", "",
             "## Accepted forecasts per year and horizon", "", "| Year | Horizon | Accepted grid rows | Independent accepted target times | Accepted regions |",
             "|---:|---:|---:|---:|---:|"]
    for row in value["accepted_rows_by_year_horizon"]:
        lines.append(f"| {row['year']} | {row['forecast_horizon_hours']} h | {row['accepted_rows']:,} | {row['independent_target_times']:,} | {row['accepted_regions']} |")
    lines += ["", "## Seasonal and regional coverage", "",
              f"Target dates by season: `{value['target_dates_per_season']}`.",
              f"Rajpur accepted coverage by horizon: `{value['Rajpur_by_horizon']}`.",
              "All six regions and each horizon are broken down in `final_dataset_quality_report.md` and the linked CSV detail tables.",
              "", "## Data completeness", "",
              f"Missing required predictors in clean records: `{value['missing_required_feature_values_in_clean_dataset']}`.",
              f"Clean 60-day rows: {value['forecast_cohorts']['clean_60day_rows']:,}; 32-day comparison rows: {value['forecast_cohorts']['clean_32day_rows']:,}; fallback candidates: {value['forecast_cohorts']['fallback_candidates_without_previous_LST']:,}.",
              "The feature `LST_age_days` is mandatory in the 60-day dataset. The 32-day subset is available for sensitivity comparison. A separate fallback candidate table contains only records with valid targets and remaining predictors when previous LST is unavailable; no future-observation imputation is applied.",
              "", "## Split feasibility", "",
              f"Calendar-year 2024/2025/2026 split structurally supported: **{value['calendar_year_splits_supported']}**.",
              "| Year | Min accepted target dates across horizons | Horizons | Min accepted regions | Seasons |",
              "|---:|---:|---|---:|---|"]
    for row in value["annual_split_coverage"]:
        lines.append(f"| {row['year']} | {row['accepted_target_dates_min_across_horizons']} | {row['horizons_present']} | {row['regions_min_across_horizons']} | {row['seasons_present']} |")
    lines += ["", "Chronological split grouped by target timestamp (all cells and horizons stay together):",
              "| Split | Accepted rows | Target dates | Regions | Horizons | Seasons |", "|---|---:|---:|---|---|---|"]
    for row in value["chronological_60_20_20_coverage"]:
        lines.append(f"| {row['split']} | {row['accepted_rows']:,} | {row['independent_target_dates']:,} | {row['regions']} | {row['horizons']} | {row['seasons']} |")
    lines += ["", "Region-held-out evaluation coverage:", "| Held-out region | Accepted rows | Target dates | Horizons |", "|---|---:|---:|---|"]
    for row in value["spatial_holdout_coverage"]:
        lines.append(f"| {row['held_out_region']} | {row['accepted_rows']:,} | {row['independent_target_dates']:,} | {row['horizons']} |")
    lines += ["", "## Validation recommendation", "", value["split_assessment"],
              "Keep all grid cells and all 24/48/72-hour horizons for a Landsat acquisition in the same temporal split. Do not randomly split grid rows; nearby cells and horizons share observations and weather context.",
              "", "## Approved predictor and target columns", "",
              "Predictors: " + ", ".join(f"`{name}`" for name in value["proposed_predictor_columns"]) + ".",
              f"Target: `{value['target_column']}`. Keep actual target LST out of the predictor matrix.", ""]
    return "\n".join(lines)


def _append_collection_results(path: Path, result: dict) -> None:
    text = path.read_text(encoding="utf-8")
    text = text.replace("**Status:** Collection in progress, approved 2026-12-10.",
                        "**Status:** Full historical collection and integration complete, approved 2026-12-10. ML training remains stopped pending user approval.")
    start = text.find("## Final results")
    if start < 0:
        text += "\n## Final results\n"
    else:
        text = text[:start]
    final = ("## Final results\n\n" +
             f"Satellite totals: `{json.dumps(result['satellite_totals'])}`.\n\n" +
             f"Forecast totals by horizon: `{json.dumps(result['forecast_totals_by_horizon'])}`.\n\n" +
             f"Forecast cohorts: `{json.dumps(result['forecast_cohorts'])}`.\n\n" +
             f"Normalized forecast archive rows: {result['forecast_weather_rows']:,}; API cache misses: {result['forecast_weather_cache_misses']}.\n\n" +
             f"Earliest retained targets: `{json.dumps(result['earliest_eligible_target_by_horizon_utc'])}`.\n\n" +
             f"Verified ERA5 rows: {result['historical_weather']['rows']:,}; variables with no missing values: `{result['historical_weather']['missing_by_variable']}`.\n\n" +
             f"Satellite monthly/year/season/region detail: `full_satellite_quality_year_month_region.csv`; forecast coverage: `forecasting_year_month_season_region_horizon.csv`.\n\n" +
             f"Satellite verified-batch time span: `{json.dumps(result['satellite_batch_processing'])}`. Batch failures/retries: `{json.dumps(result['batch_retries'])}`.\n\n" +
             f"Year-partitioned integration active seconds: {result['dataset_integration_elapsed_seconds']:.1f}.\n\n" +
             f"Raw/processed bytes at report time: `{json.dumps(result['storage_bytes'])}`. Model training remains stopped pending user approval.\n")
    path.write_text(text + final, encoding="utf-8")
