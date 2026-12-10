from __future__ import annotations
from fastapi import HTTPException


class APIError(HTTPException):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(status_code=status_code, detail={"code": code, "message": message})


def bad_request(code: str, message: str): return APIError(400, code, message)
def not_found(code: str, message: str): return APIError(404, code, message)
def unavailable(code: str, message: str): return APIError(503, code, message)
