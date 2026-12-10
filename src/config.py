"""Read and validate centralized YAML configuration."""
from pathlib import Path
from typing import Any
import yaml


def load_config(path: str | Path = "config/config.yaml") -> dict[str, Any]:
    with Path(path).open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)
