"""Urban Green Intelligence pilot pipeline command line."""
from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path

from src.config import load_config
from src.feasibility import run_weather_feasibility
from src.pipeline import (check_sentinel_reference, clean_pilot_sources, collect_elevation,
                          collect_landsat_lookback, collect_landsat_qa_audit, collect_sentinel2_lookback,
                          collect_satellite_pilot, collect_weather_pilot, verify_spatial_assets)
from src.dataset_integration import prepare_pilot_datasets
from src.reporting import record_stage
from src.weather import collect_pilot_historical_weather
from src.full_history import collect_historical_satellites, collect_historical_weather
from src.full_dataset import clean_full_satellite_sources, integrate_historical_monitoring_and_forecasts
from src.full_reporting import generate_full_historical_reports


def _initialize_gee(cfg: dict) -> None:
    from src.gee_client import initialize
    initialize(cfg["gee"]["cloud_project"])


def _print_json(value) -> None:
    print(json.dumps(value, indent=2, default=str))


def _status() -> dict:
    progress = {"weather_files": [], "verified_exports": [], "failed_exports": []}
    for path in Path("data/raw/weather").glob("historical_weather_*_pilot.csv"):
        progress["weather_files"].append({"path": str(path), "bytes": path.stat().st_size})
    db_path = Path("checkpoints/exports.sqlite")
    if db_path.exists():
        with sqlite3.connect(db_path) as db:
            db.row_factory = sqlite3.Row
            rows = [dict(row) for row in db.execute("SELECT * FROM batches ORDER BY updated_at DESC")]
        progress["verified_exports"] = [row for row in rows if row["status"] == "verified"]
        progress["failed_exports"] = [row for row in rows if row["status"] == "failed"]
        progress["all_batches"] = rows
    return progress


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/config.yaml")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--authenticate", action="store_true", help="Start the official GEE OAuth flow")
    actions.add_argument("--verify-assets", action="store_true", help="Verify and cache the two existing GEE assets")
    actions.add_argument("--weather-feasibility", action="store_true", help="Probe archived weather models and lead times")
    actions.add_argument("--collect-weather", action="store_true", help="Collect pilot ERA5 context weather")
    actions.add_argument("--check-sentinel2-reference", action="store_true", help="Export the 2025-04-23 S2 reference date")
    actions.add_argument("--collect-sentinel2-lookback", action="store_true", help="Collect S2 monthly batches from January 2025 through the pilot")
    actions.add_argument("--collect-landsat-lookback", action="store_true", help="Collect Landsat monthly batches from January 2025 through the pilot")
    actions.add_argument("--audit-landsat-qa", action="store_true", help="Collect counterfactual QA coverage metrics for the existing pilot/lookback Landsat scenes")
    actions.add_argument("--collect-satellite-pilot", action="store_true", help="Run the S2 reference check, then S2 and Landsat lookback batches")
    actions.add_argument("--collect-elevation", action="store_true", help="Extract static SRTM elevation")
    actions.add_argument("--clean-pilot-sources", action="store_true", help="Create cleaned satellite and rejection tables")
    actions.add_argument("--integrate-pilot", action="store_true", help="Create historical and forecast pilot datasets")
    actions.add_argument("--run-pilot", action="store_true", help="Run all sequential stages through final pilot review")
    actions.add_argument("--collect-full-history-satellites", action="store_true", help="Collect all configured 2018-2026 Sentinel-2 and Landsat QA monthly batches")
    actions.add_argument("--collect-full-history-weather", action="store_true", help="Collect historical ERA5 through the latest complete archived day")
    actions.add_argument("--clean-full-history-satellites", action="store_true", help="Apply approved QA rules and write year-partitioned clean satellite datasets")
    actions.add_argument("--integrate-full-history", action="store_true", help="Build year-partitioned historical monitoring and archived forecast datasets")
    actions.add_argument("--finalize-full-history-reports", action="store_true", help="Generate final data quality, collection and ML readiness reports")
    actions.add_argument("--status", action="store_true", help="Show local data and export checkpoint status")
    args = parser.parse_args()
    cfg = load_config(args.config)
    print(f"Loaded {cfg['project']['name']} configuration")

    if args.authenticate:
        from src.gee_client import authenticate
        authenticate()
        return
    if args.status:
        _print_json(_status())
        return
    if args.weather_feasibility:
        _print_json(run_weather_feasibility())
        return
    if args.collect_weather:
        frame = collect_pilot_historical_weather()
        record_stage("Weather pilot collection", {
            "rows": len(frame), "models": sorted(frame.weather_model.unique().tolist()),
            "first_time": frame.time.min(), "last_time": frame.time.max(),
            "missing_by_variable": frame[["temperature_2m", "shortwave_radiation", "precipitation", "cloud_cover"]].isna().sum().to_dict(),
        }, methodology="Collected hourly ERA5 weather at six representative region coordinates; source rows include 15-day lookback and 5-day availability estimates.")
        return

    if args.verify_assets or args.check_sentinel2_reference or args.collect_sentinel2_lookback or args.collect_landsat_lookback or args.audit_landsat_qa or args.collect_satellite_pilot or args.collect_elevation or args.clean_pilot_sources or args.integrate_pilot or args.run_pilot or args.collect_full_history_satellites:
        _initialize_gee(cfg)

    if args.collect_full_history_satellites:
        result = collect_historical_satellites()
        record_stage("Full historical satellite collection", result,
                     methodology="Collected monthly Sentinel-2 v4 observations and Landsat 8/9 quality audit tables for 2018 through 2026; reused verified monthly checkpoints and preserved all raw outputs.")
        _print_json(result)
        return
    if args.collect_full_history_weather:
        result = collect_historical_weather()
        record_stage("Full historical ERA5 collection", result,
                     methodology="Collected explicit ERA5 in resumable location-month chunks through the latest complete archived day, reusing pilot rows and caching every API response.")
        _print_json(result)
        return
    if args.clean_full_history_satellites:
        result = clean_full_satellite_sources()
        record_stage("Full historical satellite quality filtering", result,
                     methodology="Applied unchanged approved satellite QA gates and preserved rejected rows plus Landsat counterfactual coverage statistics.")
        _print_json(result)
        return
    if args.integrate_full_history:
        result = integrate_historical_monitoring_and_forecasts()
        record_stage("Full historical dataset integration", result,
                     methodology="Aligned accepted observed Landsat targets with as-of Sentinel-2, ERA5 and explicit ECMWF IFS runs; created 60-day, 32-day and fallback candidate products.")
        _print_json(result)
        return
    if args.finalize_full_history_reports:
        result = generate_full_historical_reports()
        record_stage("Full historical reporting and ML readiness review", result,
                     methodology="Reported actual full-collection counts, missingness, coverage, forecast eligibility, leakage checks, processing status and ML split feasibility without fitting a model.")
        _print_json(result)
        return

    if args.verify_assets:
        result = verify_spatial_assets()
        record_stage("Spatial asset verification", result, methodology="Verified the existing region and grid asset properties without modifying either asset.")
        _print_json(result)
        return
    if args.check_sentinel2_reference:
        result = check_sentinel_reference()
        record_stage("Sentinel-2 reference date", result, methodology="Exported and checked the single 2025-04-23 daily Sentinel-2 mosaic before larger batches.")
        _print_json(result)
        return
    if args.collect_sentinel2_lookback:
        result = collect_sentinel2_lookback()
        record_stage("Sentinel-2 pilot collection", {"batches": [str(path) for path in result]}, methodology="Collected monthly Sentinel-2 batches from the pre-pilot lookback through June 2025 after the one-date reference check passed.")
        _print_json(result)
        return
    if args.collect_landsat_lookback:
        result = collect_landsat_lookback()
        record_stage("Landsat pilot collection", {"batches": [str(path) for path in result]}, methodology="Collected separate Landsat scene observations from the pre-pilot lookback through June 2025.")
        _print_json(result)
        return
    if args.audit_landsat_qa:
        result = collect_landsat_qa_audit()
        record_stage("Landsat QA diagnostic extraction", {"batches": [str(path) for path in result]},
                     methodology="Collected leave-one-mask-out pixel-area coverage diagnostics for the already verified January-June 2025 Landsat scenes; production QA thresholds were unchanged.")
        _print_json(result)
        return
    if args.collect_satellite_pilot:
        result = collect_satellite_pilot()
        record_stage("Satellite pilot collection", result, methodology="Collected Sentinel-2 and Landsat tables in calendar-month exports, including the January-March satellite lookback.")
        _print_json(result)
        return
    if args.collect_elevation:
        result = collect_elevation()
        record_stage("Static elevation collection", {"file": str(result)}, methodology="Extracted one SRTM summary per permanent grid cell.")
        _print_json({"file": str(result)})
        return
    if args.clean_pilot_sources:
        result = clean_pilot_sources()
        record_stage("Satellite quality filtering", {key: str(value) for key, value in result.items()}, methodology="Separated accepted satellite observations from rejected rows with explicit quality reasons.")
        _print_json(result)
        return
    if args.integrate_pilot:
        result = prepare_pilot_datasets()
        record_stage("Pilot dataset integration", result, methodology="Aligned independent satellite observations to actual Landsat target times and checked source availability against issue time.")
        _print_json(result)
        return
    if args.run_pilot:
        try:
            result = verify_spatial_assets()
            record_stage("Spatial asset verification", result, methodology="Verified the existing region and grid asset properties without modifying either asset.")
            reference = check_sentinel_reference()
            record_stage("Sentinel-2 reference date", reference, methodology="Exported and checked one known Sentinel-2 date before monthly batches.")
            s2_batches = collect_sentinel2_lookback()
            record_stage("Sentinel-2 pilot collection", {"batches": [str(path) for path in s2_batches]}, methodology="Collected Sentinel-2 monthly batches from January through June 2025 after the one-date reference check passed.")
            landsat_batches = collect_landsat_lookback()
            record_stage("Landsat pilot collection", {"batches": [str(path) for path in landsat_batches]}, methodology="Collected separate Landsat scene observations from January through June 2025.")
            elevation = collect_elevation()
            record_stage("Static elevation collection", {"file": str(elevation)}, methodology="Extracted SRTM summaries over all permanent grid cells.")
            weather_path = Path(cfg["paths"]["raw"]) / f"weather/historical_weather_{cfg['weather']['historical_model']}_pilot.parquet"
            weather = collect_pilot_historical_weather() if not weather_path.exists() else None
            cleaned = clean_pilot_sources()
            record_stage("Satellite quality filtering", {key: str(value) for key, value in cleaned.items()}, methodology="Saved cleaned and rejected satellite observations without deleting raw exports.")
            result = prepare_pilot_datasets()
            result["sentinel2_batches"] = [str(path) for path in s2_batches]
            result["landsat_batches"] = [str(path) for path in landsat_batches]
            result["weather_collected_now"] = weather is not None
            record_stage("Pilot dataset integration", result, methodology="Created historical-monitoring and issue-time-aligned forecast pilot tables; stopped before full historical collection and ML training.")
            _print_json(result)
        except Exception as exc:
            record_stage("Pilot pipeline failure", {"error": str(exc)}, methodology="Pipeline stopped at the first failed stage; no later stages were submitted.")
            raise
        return

    parser.print_help()


if __name__ == "__main__":
    main()
