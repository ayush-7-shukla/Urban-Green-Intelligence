"""Temporal matching, conservative feature availability, and leakage-safe pilot records."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
import requests

from src.config import load_config
from src.quality_control import validate_forecast_leakage, validate_forecast_target_alignment
from src.weather import OpenMeteoClient


def _epoch_column(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    milliseconds = values.where(values.abs() >= 100_000_000_000, values * 1000)
    return pd.to_datetime(milliseconds, unit="ms", utc=True, errors="coerce")


def _attach_availability(frame: pd.DataFrame, generation_col: str, lag_hours: int) -> pd.DataFrame:
    result = frame.copy()
    result["_acquisition"] = _epoch_column(result["acquisition_time_utc"]) if "acquisition_time_utc" in result else _epoch_column(result["latest_acquisition_ms"])
    result["_available"] = _epoch_column(result[generation_col]) + pd.Timedelta(hours=lag_hours)
    return result


def _latest_as_of(frame: pd.DataFrame, issue: pd.Timestamp, age_limit_days: int) -> pd.Series | None:
    eligible = frame[(frame["_available"] <= issue) & (frame["_acquisition"] <= issue)].copy()
    if eligible.empty:
        return None
    eligible = eligible.sort_values(["_acquisition", "_available"], kind="stable")
    candidate = eligible.iloc[-1]
    age = (issue - candidate["_acquisition"]).total_seconds() / 86400
    return candidate if 0 <= age <= age_limit_days else None


def build_historical_monitoring(landsat: pd.DataFrame, sentinel2: pd.DataFrame,
                               elevation: pd.DataFrame, weather: pd.DataFrame | None = None) -> pd.DataFrame:
    """Keep each real Landsat label and attach the most recent earlier S2 sample."""
    cfg = load_config()["project"]
    lst = landsat.copy()
    lst["target_time"] = _epoch_column(lst["acquisition_time_utc"])
    s2 = sentinel2.copy()
    s2["_acquisition"] = _epoch_column(s2["latest_acquisition_ms"])
    s2["_generated"] = _epoch_column(s2["latest_generation_ms"])
    s2["_available"] = s2["_generated"] + pd.Timedelta(hours=int(cfg["sentinel2_availability_buffer_hours"]))
    out = []
    grouped = {key: group for key, group in s2.groupby("grid_id", sort=False)}
    for row in lst.itertuples(index=False):
        record = row._asdict()
        candidates = grouped.get(record["grid_id"])
        match = None
        if candidates is not None:
            match = _latest_as_of(
                candidates, record["target_time"], int(cfg["maximum_sentinel2_age_days"])
            )
        if match is not None:
            age = (record["target_time"] - match["_acquisition"]).total_seconds() / 86400
            if age <= float(cfg["maximum_sentinel2_age_days"]):
                record.update({"NDVI": match.get("NDVI"), "NDBI": match.get("NDBI"), "NDWI": match.get("NDWI"),
                               "sentinel_observation_time": match["_acquisition"],
                               "sentinel_available_at": match["_available"], "satellite_index_age_days": age})
            else:
                record.update({"NDVI": None, "NDBI": None, "NDWI": None,
                               "sentinel_observation_time": pd.NaT, "sentinel_available_at": pd.NaT,
                               "satellite_index_age_days": age})
        else:
            record.update({"NDVI": None, "NDBI": None, "NDWI": None,
                           "sentinel_observation_time": pd.NaT, "sentinel_available_at": pd.NaT,
                           "satellite_index_age_days": None})
        out.append(record)
    result = pd.DataFrame(out).merge(elevation[["grid_id", "elevation_m", "valid_fraction"]], on="grid_id", how="left", suffixes=("", "_elevation"))
    if weather is not None:
        wx = weather.copy()
        wx["time"] = pd.to_datetime(wx["time"], utc=True)
        # Historical analysis uses a retrospective ERA5 context series; it is
        # never treated as a forecast-time input in Dataset B.
        weather_columns = ["region_name", "time", "temperature_2m", "shortwave_radiation", "precipitation", "cloud_cover"]
        matched = []
        for region, left in result.groupby("region_name", sort=False):
            right = wx.loc[wx["region_name"] == region, weather_columns].sort_values("time")
            if right.empty:
                continue
            left = left.sort_values("target_time")
            merged = pd.merge_asof(left, right.drop(columns="region_name"), left_on="target_time", right_on="time", direction="backward")
            matched.append(merged)
        if matched:
            result = pd.concat(matched, ignore_index=True).rename(columns={
                "temperature_2m": "historical_temperature_2m",
                "shortwave_radiation": "historical_shortwave_radiation",
                "precipitation": "historical_precipitation",
                "cloud_cover": "historical_cloud_cover",
                "time": "historical_weather_time",
            })
    return result


def build_forecasting_candidates(target_landsat: pd.DataFrame, prior_landsat: pd.DataFrame,
                                 sentinel2: pd.DataFrame, elevation: pd.DataFrame,
                                 historical_weather: pd.DataFrame,
                                 client: OpenMeteoClient | None = None) -> pd.DataFrame:
    """One candidate row per real LST label, grid and horizon; never fills labels."""
    cfg = load_config()
    project = cfg["project"]
    wx_cfg = cfg["weather"]
    client = client or OpenMeteoClient()

    targets = target_landsat.copy()
    targets["target_time"] = _epoch_column(targets["acquisition_time_utc"])
    prior = _attach_availability(prior_landsat, "product_generated_ms", int(project["landsat_availability_buffer_hours"]))
    sentinel = _attach_availability(sentinel2, "latest_generation_ms", int(project["sentinel2_availability_buffer_hours"]))
    weather = historical_weather.copy()
    weather["time"] = pd.to_datetime(weather["time"], utc=True)
    weather["historical_available_at"] = pd.to_datetime(weather["historical_available_at"], utc=True)
    weather_by_region = {name: group.sort_values("time").reset_index(drop=True)
                         for name, group in weather.groupby("region_name", sort=False)}
    grid_by_id = elevation.drop_duplicates("grid_id").set_index("grid_id")
    prior_by_id = {key: frame for key, frame in prior.groupby("grid_id", sort=False)}
    sentinel_by_id = {key: frame for key, frame in sentinel.groupby("grid_id", sort=False)}
    locations = {loc["region_name"]: loc for loc in wx_cfg["representative_locations"]}

    target_rows = []
    archive_start = pd.to_datetime(wx_cfg.get(
        "forecast_archive_start_utc", project.get("forecast_archive_start_utc", "2024-03-14T00:00:00Z")
    ), utc=True)
    for row in targets.itertuples(index=False):
        target = row._asdict()
        if pd.isna(target["target_time"]) or not target.get("quality_pass", True):
            continue
        for horizon in project["forecast_horizons_hours"]:
            issue = target["target_time"] - pd.Timedelta(hours=int(horizon))
            run_time = client.select_available_run(
                issue.to_pydatetime(), availability_lag_hours=int(wx_cfg["forecast_run_availability_lag_hours"])
            )
            if pd.Timestamp(run_time) >= archive_start:
                target_rows.append((target, int(horizon), issue, run_time))

    # Fetch one archive response per unique region, run cycle, and target valid hour,
    # independent of the number of grid cells represented by that weather point.
    wx_rows: dict[tuple[str, pd.Timestamp, int], dict[str, Any]] = {}
    wx_errors: dict[tuple[str, pd.Timestamp, int], str] = {}
    lag = int(wx_cfg["forecast_run_availability_lag_hours"])
    for target, horizon, issue, run_time in target_rows:
        region = str(target["region_name"])
        location = locations[region]
        target_hour = target["target_time"].floor("h").to_pydatetime()
        issue_dt = issue.to_pydatetime()
        available_at = run_time + timedelta(hours=lag)
        if available_at > issue_dt:
            raise ValueError("Selected archived weather run was not yet available by issue time")
        cache_key = (region, pd.Timestamp(target_hour), int(horizon))
        if cache_key not in wx_rows:
            try:
                wx_rows[cache_key] = client.fetch_forecast_run(
                    float(location["latitude"]), float(location["longitude"]), run_time,
                    target_hour.replace(tzinfo=timezone.utc)
                )
            except (ValueError, requests.HTTPError) as exc:
                detail = str(exc).casefold()
                response = getattr(exc, "response", None)
                if response is not None:
                    try:
                        payload = response.json()
                        detail += " " + str(payload.get("reason", payload.get("message", ""))).casefold()
                    except ValueError:
                        pass
                unavailable = any(token in detail for token in (
                    "no data", "not available", "run not found", "no forecast for run",
                    "does not exist", "cannot find the requested run", "run is not available",
                ))
                if not unavailable:
                    raise
                wx_rows[cache_key] = None
                wx_errors[cache_key] = str(exc)

    records = []
    rainfall_delay = pd.Timedelta(hours=int(wx_cfg["historical_weather_availability_lag_hours"]))
    for target, horizon, issue, run_time in target_rows:
        grid_id = target["grid_id"]
        region = str(target["region_name"])
        issue_dt = issue.to_pydatetime()
        target_time = target["target_time"]
        rec: dict[str, Any] = {
            "grid_id": grid_id, "region_id": target["region_id"], "region_name": region,
            "latitude": target["latitude"], "longitude": target["longitude"],
            "forecast_issue_time": issue.isoformat(), "target_time": target_time.isoformat(),
            "forecast_horizon_hours": horizon, "month": target_time.month,
            "target_LST_Celsius": target.get("LST_Celsius"),
            "target_source_image_ids": target.get("source_image_ids"),
            "target_valid_fraction": target.get("valid_fraction"),
            "target_satellite_acquisition_time": target_time.isoformat(),
        }
        reasons = []
        previous = _latest_as_of(prior_by_id.get(grid_id, prior.iloc[0:0]), issue,
                                 int(project["maximum_previous_lst_age_days"]))
        if previous is None:
            reasons.append("missing_or_stale_previous_LST")
        else:
            rec.update({
                "previous_LST_Celsius": previous.get("LST_Celsius"),
                "previous_LST_observation_time": previous["_acquisition"].isoformat(),
                "previous_LST_available_at": previous["_available"].isoformat(),
                "LST_age_days": (issue - previous["_acquisition"]).total_seconds() / 86400,
            })
        indices = _latest_as_of(sentinel_by_id.get(grid_id, sentinel.iloc[0:0]), issue,
                                int(project["maximum_sentinel2_age_days"]))
        if indices is None:
            reasons.append("missing_or_stale_sentinel_indices")
        else:
            rec.update({"NDVI": indices.get("NDVI"), "NDBI": indices.get("NDBI"), "NDWI": indices.get("NDWI"),
                        "sentinel_observation_time": indices["_acquisition"].isoformat(),
                        "sentinel_available_at": indices["_available"].isoformat(),
                        "satellite_index_age_days": (issue - indices["_acquisition"]).total_seconds() / 86400})

        # ERA5 is a reanalysis delivered with a documented 5-day delay. Use the
        # latest complete 7-day window whose full availability precedes this issue time.
        window_end = (issue - rainfall_delay).floor("h")
        window_start = window_end - pd.Timedelta(days=7)
        region_weather = weather_by_region.get(region)
        if region_weather is None:
            series = pd.DataFrame(columns=["time", "precipitation", "historical_available_at"])
        else:
            time_values = region_weather["time"].array
            left = time_values.searchsorted(window_start, side="right")
            right = time_values.searchsorted(window_end, side="right")
            series = region_weather.iloc[left:right]
            series = series.loc[series["historical_available_at"] <= issue]
        rainfall = pd.to_numeric(series["precipitation"], errors="coerce").dropna()
        if len(rainfall) != 168:
            reasons.append("incomplete_available_7day_rainfall_window")
        else:
            rec["previous_7day_rainfall"] = float(rainfall.sum())
            rec["rainfall_window_start_time"] = window_start.isoformat()
            rec["rainfall_window_end_time"] = window_end.isoformat()
            rec["rainfall_data_available_at"] = series["historical_available_at"].max().isoformat()

        if grid_id not in grid_by_id.index or pd.isna(grid_by_id.loc[grid_id].get("elevation_m")):
            reasons.append("missing_elevation")
        else:
            rec["elevation_m"] = grid_by_id.loc[grid_id]["elevation_m"]

        target_hour = target_time.floor("h")
        wx = wx_rows[(region, pd.Timestamp(target_hour), horizon)]
        if wx is None:
            reasons.append("archived_forecast_run_unavailable")
            wx = {}
        rec.update({
            "forecast_air_temperature": wx.get("temperature_2m"),
            "forecast_solar_radiation": wx.get("shortwave_radiation"),
            "forecast_precipitation": wx.get("precipitation"),
            "forecast_cloud_cover": wx.get("cloud_cover"),
            "weather_forecast_error": wx_errors.get((region, pd.Timestamp(target_hour), horizon)),
            "weather_model": wx.get("weather_model"),
            "weather_forecast_initialization_time": wx.get("forecast_initialization_time"),
            "weather_forecast_available_at": wx.get("weather_forecast_available_at"),
            "weather_forecast_valid_time": wx.get("weather_forecast_valid_time"),
            "weather_forecast_lead_hours": wx.get("weather_forecast_lead_hours"),
            "weather_data_retrieved_at": wx.get("weather_retrieved_at"),
            "weather_location_latitude": locations[region]["latitude"],
            "weather_location_longitude": locations[region]["longitude"],
        })
        for value_name in ("forecast_air_temperature", "forecast_solar_radiation", "forecast_precipitation", "forecast_cloud_cover"):
            if pd.isna(rec[value_name]):
                reasons.append(f"missing_{value_name}")
        rec["quality_pass"] = not reasons
        rec["rejection_reason"] = ";".join(reasons) if reasons else None
        records.append(rec)

    result = pd.DataFrame(records)
    if result.empty:
        return result
    result["weather_forecast_available_at"] = pd.to_datetime(result["weather_forecast_available_at"], utc=True)
    result["rainfall_data_available_at"] = pd.to_datetime(result.get("rainfall_data_available_at"), utc=True, errors="coerce")
    aligned = result.dropna(subset=["weather_forecast_valid_time"]).copy()
    if not aligned.empty:
        validate_forecast_target_alignment(aligned)
    # Rows missing required data keep their rejection reason; leakage is still checked
    # for populated feature availability times.
    checks = result.dropna(subset=["previous_LST_available_at", "sentinel_available_at",
                                   "rainfall_data_available_at", "weather_forecast_available_at"]).copy()
    if not checks.empty:
        validate_forecast_leakage(checks, ["previous_LST_available_at", "sentinel_available_at",
                                          "rainfall_data_available_at", "weather_forecast_available_at"])
    if result.duplicated(["grid_id", "target_time", "forecast_horizon_hours"]).any():
        raise ValueError("Forecast key grid_id + target_time + horizon is not unique")
    return result
