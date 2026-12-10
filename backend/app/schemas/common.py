from pydantic import BaseModel
from typing import Any


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    status: str = "error"
    error: ErrorBody


class Envelope(BaseModel):
    status: str = "success"
    data: Any
    metadata: dict[str, Any] = {}
