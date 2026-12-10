"""Cached Open-Meteo access with explicit historical and forecast model provenance."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pandas as pd
import requests

from src.config import load_config
from src.quality_control import validate_weather_values

FORECAST_VARIABLES = ("temperature_2m", "shortwave_radiation", "precipitation", "cloud_cover")


class OpenMeteoClient:
    def __init__(self, cache_dir: str | Path = "data/raw/weather/cache") -> None:
        self.cfg = load_config()["weather"]
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.session = requests.Session()
        self.timeout = int(self.cfg.get("request_timeout_seconds", 45))
        self.min_interval = float(self.cfg.get("minimum_request_interval_seconds", 1.0))
        self._last_request = 0.0
        self.cache_misses = 0
        self.forecast_run_rows: dict[tuple[float, float, str], list[dict[str, Any]]] = {}

    def _get(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        key = hashlib.sha256((endpoint + "?" + urlencode(params, doseq=True)).encode()).hexdigest()
        path = self.cache_dir / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        self.cache_misses += 1
        for attempt in range(5):
            delay = self.min_interval - (time.monotonic() - self._last_request)
            if delay > 0:
                time.sleep(delay)
            try:
                response = self.session.get(endpoint, params=params, timeout=self.timeout)
                self._last_request = time.monotonic()
                response.raise_for_status()
                data = response.json()
                if data.get("error"):
                    raise ValueError(data.get("reason", "Open-Meteo returned an error"))
                path.write_text(json.dumps(data), encoding="utf-8")
                return data
            except requests.HTTPError as exc:
                # A client error such as an unavailable historical run is
                # deterministic. Let the caller record that run as unavailable
                # instead of sleeping through transient-error retries.
                if exc.response is not None and 400 <= exc.response.status_code < 500 \
                        and exc.response.status_code != 429:
                    raise
                if attempt == 4:
                    raise
                time.sleep(min(2**attempt, 30))
            except (requests.RequestException, ValueError):
                if attempt == 4:
                    raise
                time.sleep(min(2**attempt, 30))
        raise RuntimeError("Open-Meteo request retry loop exited unexpectedly")

    def probe_previous_runs(self, latitude: float, longitude: float, start: str, end: str,
                            model: str = "ecmwf_ifs025") -> dict[str, Any]:
        """Measure availability without treating lead offsets as run timestamps."""
        hourly = [f"{variable}_previous_day{offset}" for variable in FORECAST_VARIABLES for offset in (1, 2, 3)]
        data = self._get(self.cfg["previous_runs_endpoint"], {
            "latitude": latitude, "longitude": longitude, "hourly": ",".join(hourly),
            "start_date": start, "end_date": end, "timezone": "UTC", "models": model,
        })
        times = data.get("hourly", {}).get("time", [])
        columns = data.get("hourly", {})
        counts = {name: sum(value is not None for value in columns.get(name, [])) for name in hourly}
        return {
            "model_selector": model, "start": start, "end": end, "row_count": len(times),
            "first_time": times[0] if times else None, "last_time": times[-1] if times else None,
            "units": data.get("hourly_units", {}), "non_null_counts": counts,
            "elevation": data.get("elevation"), "timezone": data.get("timezone"),
            "lead_semantics": "previous_day1/2/3 are documented fixed 24/48/72-hour offsets from valid time; no exact run ID or publication timestamp is exposed by these fields.",
        }

    @staticmethod
    def select_available_run(issue_time: datetime, availability_lag_hours: int = 6) -> datetime:
        """Choose the latest six-hour ECMWF cycle conservatively available at issue time."""
        if issue_time.tzinfo is None:
            raise ValueError("issue_time must be timezone-aware")
        latest_init = issue_time.astimezone(timezone.utc) - timedelta(hours=availability_lag_hours)
        cycle_hour = (latest_init.hour // 6) * 6
        return latest_init.replace(hour=cycle_hour, minute=0, second=0, microsecond=0)

    def fetch_forecast_run(self, latitude: float, longitude: float, run_time: datetime,
                           target_time: datetime) -> dict[str, Any]:
        run_time = run_time.astimezone(timezone.utc)
        target_time = target_time.astimezone(timezone.utc)
        data = self._get(self.cfg["single_runs_endpoint"], {
            "latitude": latitude, "longitude": longitude,
            "hourly": ",".join(FORECAST_VARIABLES), "run": run_time.strftime("%Y-%m-%dT%H:%M"),
            "forecast_days": 5, "timezone": "UTC", "models": self.cfg["forecast_model"],
        })
        hourly = data.get("hourly", {})
        times = pd.to_datetime(hourly.get("time", []), utc=True)
        run_key = (round(float(latitude), 6), round(float(longitude), 6), run_time.isoformat())
        if run_key not in self.forecast_run_rows:
            available_at = run_time + timedelta(hours=int(self.cfg["forecast_run_availability_lag_hours"]))
            location = next((item for item in self.cfg["representative_locations"]
                             if round(float(item["latitude"]), 6) == round(float(latitude), 6)
                             and round(float(item["longitude"]), 6) == round(float(longitude), 6)), None)
            self.forecast_run_rows[run_key] = [{
                "weather_model": self.cfg["forecast_model"],
                "region_name": location["region_name"] if location else None,
                "weather_forecast_initialization_time": run_time.isoformat().replace("+00:00", "Z"),
                "weather_forecast_available_at": available_at.isoformat().replace("+00:00", "Z"),
                "weather_forecast_valid_time": stamp.isoformat().replace("+00:00", "Z"),
                "weather_forecast_lead_hours": (stamp.to_pydatetime() - run_time).total_seconds() / 3600,
                "weather_location_latitude": float(latitude), "weather_location_longitude": float(longitude),
                "weather_grid_latitude": data.get("latitude"), "weather_grid_longitude": data.get("longitude"),
                "weather_grid_elevation_m": data.get("elevation"),
                "weather_attribution": "Weather data by Open-Meteo.com",
                **{name: (hourly.get(name, [None] * len(times))[i] if i < len(hourly.get(name, [])) else None)
                   for name in FORECAST_VARIABLES},
            } for i, stamp in enumerate(times)]
        target = pd.Timestamp(target_time)
        matches = [i for i, stamp in enumerate(times) if stamp == target]
        if len(matches) != 1:
            raise ValueError(f"Run {run_time.isoformat()} does not contain one hourly value for {target.isoformat()}")
        i = matches[0]
        values = {name: hourly.get(name, [None] * len(times))[i] for name in FORECAST_VARIABLES}
        return {
            **values,
            "forecast_initialization_time": run_time.isoformat().replace("+00:00", "Z"),
            "weather_forecast_valid_time": target.isoformat().replace("+00:00", "Z"),
            "weather_forecast_lead_hours": (target.to_pydatetime() - run_time).total_seconds() / 3600,
            "weather_forecast_available_at": (run_time + timedelta(hours=int(self.cfg["forecast_run_availability_lag_hours"]))).isoformat().replace("+00:00", "Z"),
            "weather_model": self.cfg["forecast_model"],
            "weather_model_grid_elevation_m": data.get("elevation"),
            "weather_units": data.get("hourly_units", {}),
            "weather_endpoint": self.cfg["single_runs_endpoint"],
            "weather_retrieved_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        }

    def fetch_historical_hourly(self, latitude: float, longitude: float, start: date, end: date) -> pd.DataFrame:
        """Fetch historical model analysis/reanalysis; this is not archived forecast data."""
        data = self._get(self.cfg["historical_endpoint"], {
            "latitude": latitude, "longitude": longitude,
            "start_date": start.isoformat(), "end_date": end.isoformat(),
            "hourly": ",".join(FORECAST_VARIABLES), "timezone": "UTC",
            "models": self.cfg["historical_model"],
        })
        hourly = pd.DataFrame(data.get("hourly", {}))
        if "time" not in hourly:
            raise ValueError("Historical response has no hourly time column")
        hourly["time"] = pd.to_datetime(hourly["time"], utc=True)
        hourly["weather_model"] = self.cfg["historical_model"]
        hourly["weather_endpoint"] = self.cfg["historical_endpoint"]
        hourly["weather_grid_latitude"] = data.get("latitude")
        hourly["weather_grid_longitude"] = data.get("longitude")
        hourly["weather_grid_elevation_m"] = data.get("elevation")
        hourly["weather_attribution"] = "Weather data by Open-Meteo.com"
        hourly["retrieved_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        hourly.attrs["units"] = data.get("hourly_units", {})
        hourly.attrs["elevation_m"] = data.get("elevation")
        return hourly


def verify_forecast_availability(latitude: float = 30.324414, longitude: float = 78.041826,
                                 start: str = "2025-04-01", end: str = "2025-04-30") -> dict[str, Any]:
    client = OpenMeteoClient()
    result = client.probe_previous_runs(latitude, longitude, start, end)
    expected = result["row_count"]
    result["coverage_pass"] = expected > 0 and all(
        count == expected for count in result["non_null_counts"].values()
    )
    return result


def collect_pilot_historical_weather() -> pd.DataFrame:
    """Collect only six documented representative coordinates, not 2,400 grid cells."""
    cfg = load_config()
    project = cfg["project"]
    start = date.fromisoformat(project["pilot_start"]) - timedelta(days=int(project["weather_lookback_days"]))
    end_exclusive = date.fromisoformat(project["pilot_end_exclusive"])
    client = OpenMeteoClient()
    pieces = []
    for location in client.cfg["representative_locations"]:
        frame = client.fetch_historical_hourly(
            float(location["latitude"]), float(location["longitude"]), start,
            end_exclusive - timedelta(days=1),
        )
        frame["region_name"] = location["region_name"]
        frame["latitude"] = float(location["latitude"])
        frame["longitude"] = float(location["longitude"])
        frame["historical_available_at"] = frame["time"] + pd.Timedelta(
            hours=int(client.cfg["historical_weather_availability_lag_hours"])
        )
        missing = frame[list(FORECAST_VARIABLES)].isna().sum()
        if missing.any():
            raise ValueError(f"Historical model {client.cfg['historical_model']} has missing requested variables at {location['region_name']}: {missing[missing > 0].to_dict()}")
        pieces.append(frame)
    result = pd.concat(pieces, ignore_index=True)
    validate_weather_values(result)
    output_dir = Path(cfg["paths"]["raw"]) / "weather"
    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"historical_weather_{client.cfg['historical_model']}_pilot"
    result.to_csv(output_dir / f"{stem}.csv", index=False)
    result.to_parquet(output_dir / f"{stem}.parquet", index=False)
    return result
