"""Run focused, reproducible public-API feasibility checks and save raw summaries."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from src.config import load_config
from src.weather import FORECAST_VARIABLES, OpenMeteoClient


def run_weather_feasibility() -> dict:
    cfg = load_config()
    weather_cfg = cfg["weather"]
    point = next(item for item in weather_cfg["representative_locations"] if item["region_name"] == "Clock Tower")
    lat, lon = float(point["latitude"]), float(point["longitude"])
    client = OpenMeteoClient()

    previous = client.probe_previous_runs(lat, lon, "2025-04-01", "2025-04-30", model="ecmwf_ifs025")
    previous["coverage_pass"] = previous["row_count"] > 0 and all(
        count == previous["row_count"] for count in previous["non_null_counts"].values()
    )

    run = datetime(2025, 4, 1, 0, tzinfo=timezone.utc)
    single = client._get(weather_cfg["single_runs_endpoint"], {
        "latitude": lat, "longitude": lon, "hourly": ",".join(FORECAST_VARIABLES),
        "run": run.strftime("%Y-%m-%dT%H:%M"), "forecast_days": 4, "timezone": "UTC",
        "models": weather_cfg["forecast_model"],
    })
    series = single.get("hourly", {})
    times = pd.to_datetime(series.get("time", []), utc=True)
    samples = []
    for horizon in (24, 48, 72):
        valid = pd.Timestamp(run) + pd.Timedelta(hours=horizon)
        matches = [i for i, value in enumerate(times) if value == valid]
        samples.append({
            "nominal_lead_hours_from_run_initialization": horizon,
            "run_initialization_time": run.isoformat().replace("+00:00", "Z"),
            "valid_time": valid.isoformat().replace("+00:00", "Z"),
            "available_variables": {name: series.get(name, [None] * len(times))[matches[0]] if matches else None
                                    for name in FORECAST_VARIABLES},
            "all_variables_non_null": len(matches) == 1 and all(series.get(name, [None] * len(times))[matches[0]] is not None for name in FORECAST_VARIABLES),
        })

    hist = client.fetch_historical_hourly(lat, lon, pd.Timestamp("2025-04-01").date(), pd.Timestamp("2025-04-02").date())
    hist_count = {name: int(hist[name].notna().sum()) for name in FORECAST_VARIABLES}
    result = {
        "checked_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "location": {"name": "Clock Tower", "requested_latitude": lat, "requested_longitude": lon,
                     "model_grid_latitude": single.get("latitude"), "model_grid_longitude": single.get("longitude"),
                     "elevation_m": single.get("elevation")},
        "previous_runs": previous,
        "previous_runs_explanation": (
            "Open-Meteo defines previous_day1/2/3 as the value predicted 24/48/72 hours before each valid time. "
            "These fields do not expose an individual run identifier or exact publication timestamp; they are not "
            "used as if they did."
        ),
        "single_runs": {
            "endpoint": weather_cfg["single_runs_endpoint"], "model_selector": weather_cfg["forecast_model"],
            "samples_from_one_run": samples,
            "run_availability_assumption": "Use initialization time + 6 hours as a conservative availability bound; Open-Meteo says global forecasts typically take 4–6 hours after initialization to distribute. This is an assumption, not an exact per-run publication timestamp.",
        },
        "historical_archive": {
            "model_selector": weather_cfg["historical_model"],
            "units": hist.attrs.get("units", {}), "non_null_counts_2025_04_01_to_02": hist_count,
            "historical_data_availability_assumption": "ERA5 is updated daily with a documented 5-day delay; rainfall features use only time steps whose +120 h availability is no later than issue time.",
        },
        "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
    }
    report = Path(cfg["paths"]["reports"]) / "weather_feasibility.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result
