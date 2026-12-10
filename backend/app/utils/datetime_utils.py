from __future__ import annotations
from datetime import datetime, timezone
from .serialization import pd
from ..errors import bad_request


def parse_utc(value: str | datetime, field="timestamp") -> datetime:
    try: dt=pd.Timestamp(value).to_pydatetime()
    except Exception: raise bad_request("INVALID_TIMESTAMP",f"{field} must be an ISO 8601 timestamp.")
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise bad_request("INVALID_TIMESTAMP",f"{field} must include a UTC offset.")
    return dt.astimezone(timezone.utc)


def iso_utc(value) -> str:
    return pd.Timestamp(value).tz_convert("UTC").isoformat()
