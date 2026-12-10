from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    application: str
    api_version: str
    environment: str
    started_at_utc: str
    uptime_seconds: float
