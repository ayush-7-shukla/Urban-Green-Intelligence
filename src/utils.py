"""Shared paths, UTC timestamps, and small data helpers."""
from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from src.config import load_config


def utc_iso(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("Timestamp must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def configured_path(section: str, filename: str | Path) -> Path:
    cfg = load_config()
    path = Path(cfg["paths"][section]) / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def date_range(start: str | date, end_exclusive: str | date) -> tuple[date, date]:
    start_date = date.fromisoformat(start) if isinstance(start, str) else start
    end_date = date.fromisoformat(end_exclusive) if isinstance(end_exclusive, str) else end_exclusive
    if end_date <= start_date:
        raise ValueError("End date must be later than start date")
    return start_date, end_date


def finite_number(value: Any) -> bool:
    try:
        return value is not None and float(value) == float(value) and abs(float(value)) != float("inf")
    except (TypeError, ValueError):
        return False
