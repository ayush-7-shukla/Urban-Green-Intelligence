"""Resumable full historical data collection and final source tables."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from src.config import load_config
from src.landsat import QA_AUDIT_COLUMNS
from src.pipeline import collect_monthly
from src.sentinel2 import OUTPUT_COLUMNS as S2_COLUMNS, build_month_collection
from src.landsat import build_month_collection as build_landsat_collection
from src.weather import FORECAST_VARIABLES, OpenMeteoClient
from src.quality_control import validate_weather_values


def collect_historical_satellites() -> dict:
    cfg = load_config()
    start = cfg["project"]["historical_start"]
    end = cfg["project"]["historical_satellite_end_exclusive"]
    s2 = collect_monthly("sentinel2_v4", start, end, build_month_collection, S2_COLUMNS)
    landsat = collect_monthly("landsat_qa_audit", start, end,
                              lambda a, b: build_landsat_collection(a, b, qa_audit=True),
                              QA_AUDIT_COLUMNS)
    result = {
        "start_inclusive": start, "end_exclusive": end,
        "sentinel2_batches": len(s2), "landsat_qa_batches": len(landsat),
        "sentinel2_paths": [str(p) for p in s2], "landsat_qa_paths": [str(p) for p in landsat],
    }
    _write_json(Path(cfg["paths"]["reports"]) / "full_satellite_collection_status.json", result)
    return result


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _write_verified_chunk(path: Path, frame: pd.DataFrame, metadata: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp.parquet")
    frame.to_parquet(temp, index=False)
    temp.replace(path)
    record = {**metadata, "rows": len(frame), "sha256": _digest(path)}
    path.with_suffix(".json").write_text(json.dumps(record, indent=2), encoding="utf-8")


def _verified_chunk(path: Path) -> bool:
    meta_path = path.with_suffix(".json")
    if not path.exists() or not meta_path.exists():
        return False
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return meta.get("sha256") == _digest(path)
    except (OSError, ValueError, json.JSONDecodeError):
        return False


def _pilot_weather() -> pd.DataFrame:
    path = Path("data/raw/weather/historical_weather_era5_pilot.parquet")
    if not path.exists():
        return pd.DataFrame()
    frame = pd.read_parquet(path)
    frame["time"] = pd.to_datetime(frame["time"], utc=True)
    return frame


def _fetch_missing_hourly(client: OpenMeteoClient, location: dict, start: pd.Timestamp,
                          end_exclusive: pd.Timestamp) -> pd.DataFrame:
    """Fetch inclusive calendar dates for an uncovered interval."""
    if start >= end_exclusive:
        return pd.DataFrame()
    piece = client.fetch_historical_hourly(
        float(location["latitude"]), float(location["longitude"]),
        start.date(), (end_exclusive - pd.Timedelta(days=1)).date(),
    )
    piece["region_name"] = location["region_name"]
    piece["latitude"] = float(location["latitude"])
    piece["longitude"] = float(location["longitude"])
    piece["historical_available_at"] = piece["time"] + pd.Timedelta(
        hours=int(client.cfg["historical_weather_availability_lag_hours"])
    )
    return piece


def collect_historical_weather() -> dict:
    """Collect ERA5 in resumable monthly/location chunks, reusing pilot rows."""
    cfg = load_config()
    project, weather_cfg = cfg["project"], cfg["weather"]
    start = pd.Timestamp(project["historical_start"], tz="UTC")
    end_exclusive = pd.Timestamp(project["historical_weather_end_exclusive"], tz="UTC")
    pilot = _pilot_weather()
    client = OpenMeteoClient()
    chunk_dir = Path(cfg["paths"]["raw"]) / "weather" / "era5_historical_monthly"
    locations = weather_cfg["representative_locations"]
    chunks, cached, downloaded, pilot_rows_reused = [], 0, 0, 0
    cursor = start
    while cursor < end_exclusive:
        month_end = (cursor + pd.offsets.MonthBegin(1)).normalize()
        if month_end <= cursor:
            month_end = cursor + pd.offsets.MonthBegin(1)
        stop = min(month_end, end_exclusive)
        for loc in locations:
            slug = re.sub(r"[^a-z0-9]+", "_", loc["region_name"].lower()).strip("_")
            path = chunk_dir / slug / f"{cursor:%Y-%m}.parquet"
            if _verified_chunk(path):
                chunks.append(path)
                cached += 1
                continue
            reused = pilot.loc[(pilot["region_name"] == loc["region_name"])
                               & pilot["time"].ge(cursor) & pilot["time"].lt(stop)].copy()
            pilot_rows_reused += len(reused)
            pieces = [reused] if not reused.empty else []
            if reused.empty:
                pieces.append(_fetch_missing_hourly(client, loc, cursor, stop))
            else:
                covered_start, covered_end = reused["time"].min(), reused["time"].max()
                if covered_start > cursor:
                    pieces.insert(0, _fetch_missing_hourly(client, loc, cursor, covered_start.floor("D")))
                if covered_end < stop - pd.Timedelta(hours=1):
                    missing_start = covered_end.floor("D") + pd.Timedelta(days=1)
                    if missing_start < stop:
                        pieces.append(_fetch_missing_hourly(client, loc, missing_start, stop))
            frame = pd.concat([p for p in pieces if not p.empty], ignore_index=True)
            frame = frame.drop_duplicates("time", keep="first").sort_values("time")
            expected = int((stop - cursor).total_seconds() // 3600)
            if len(frame) != expected:
                raise ValueError(f"ERA5 incomplete for {loc['region_name']} {cursor:%Y-%m}: {len(frame)} of {expected} hours")
            if frame[list(FORECAST_VARIABLES)].isna().any().any():
                raise ValueError(f"ERA5 variables missing for {loc['region_name']} {cursor:%Y-%m}")
            frame["historical_available_at"] = pd.to_datetime(frame["time"], utc=True) + pd.Timedelta(
                hours=int(weather_cfg["historical_weather_availability_lag_hours"])
            )
            frame["weather_attribution"] = "Weather data by Open-Meteo.com"
            validate_weather_values(frame)
            _write_verified_chunk(path, frame, {
                "model": weather_cfg["historical_model"], "region": loc["region_name"],
                "start": cursor.isoformat(), "end_exclusive": stop.isoformat(),
                "reused_pilot_rows": len(reused),
            })
            chunks.append(path)
            downloaded += 1
            if downloaded % 12 == 0:
                _write_json(Path(cfg["paths"]["reports"]) / "historical_weather_collection_status.json", {
                    "chunks_complete": downloaded + cached, "chunks_new_this_run": downloaded,
                    "chunks_reused": cached, "last_region": loc["region_name"],
                    "last_month": cursor.strftime("%Y-%m"), "updated_at_utc": pd.Timestamp.now(tz="UTC").isoformat(),
                })
        cursor = stop

    all_chunks = [pd.read_parquet(path) for path in sorted(set(chunks))]
    result = pd.concat(all_chunks, ignore_index=True).sort_values(["region_name", "time"])
    if result.duplicated(["region_name", "time"]).any():
        raise ValueError("Duplicate region-hour rows in historical weather dataset")
    validate_weather_values(result)
    out = Path(cfg["paths"]["processed"]) / "weather"
    out.mkdir(parents=True, exist_ok=True)
    result.to_parquet(out / "historical_era5_2018_2026.parquet", index=False)
    result.to_csv(out / "historical_era5_2018_2026.csv", index=False)
    summary = {
        "model": weather_cfg["historical_model"], "start": start.isoformat(),
        "end_exclusive": end_exclusive.isoformat(), "rows": len(result),
        "regions": result["region_name"].nunique(),
        "hours_per_region": result.groupby("region_name")["time"].nunique().to_dict(),
        "missing_by_variable": result[list(FORECAST_VARIABLES)].isna().sum().to_dict(),
        "monthly_chunks": len(chunks), "chunks_created_this_run": downloaded,
        "existing_chunks_reused": cached, "pilot_rows_reused": pilot_rows_reused,
        "open_meteo_cache_misses_this_run": client.cache_misses,
        "parquet": str(out / "historical_era5_2018_2026.parquet"),
        "csv": str(out / "historical_era5_2018_2026.csv"),
    }
    _write_json(Path(cfg["paths"]["reports"]) / "historical_weather_collection_status.json", summary)
    return summary
