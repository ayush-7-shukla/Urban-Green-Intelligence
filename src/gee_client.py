"""Earth Engine initialization and authentication helpers."""
from __future__ import annotations

import ee


def initialize(project_id: str) -> None:
    """Initialize the official Earth Engine Python client for a Cloud project."""
    ee.Initialize(project=project_id)


def authenticate() -> None:
    """Start Google's official interactive Earth Engine OAuth flow."""
    ee.Authenticate()
