"""Backend configuration; paths are resolved from this module, not the shell cwd."""
from __future__ import annotations
import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    project_root: Path
    api_prefix: str = "/api/v1"
    api_version: str = "1.0.0"
    host: str = "127.0.0.1"
    port: int = 8001
    allowed_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    logging_level: str = "INFO"
    cache_maxsize: int = 3
    max_sample_size: int = 1000
    max_geometry_response_bytes: int = 8_000_000
    inference_cache_size: int = 2

    @property
    def app_data_root(self) -> Path: return self.project_root / "data" / "app" / "v1"
    @property
    def manifest_path(self) -> Path: return self.app_data_root / "APP_DATA_MANIFEST.json"
    @property
    def model_root(self) -> Path: return self.project_root / "models" / "ml_phase2_v1"
    @property
    def heat_risk_root(self) -> Path: return self.project_root / "data" / "app" / "heat_risk_v1"


def get_settings() -> Settings:
    root = Path(os.getenv("UGI_PROJECT_ROOT", Path(__file__).resolve().parents[2])).resolve()
    origins = tuple(x.strip() for x in os.getenv("UGI_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip())
    return Settings(project_root=root, api_prefix=os.getenv("UGI_API_PREFIX", "/api/v1"),
                    api_version=os.getenv("UGI_API_VERSION", "1.0.0"),
                    host=os.getenv("UGI_HOST", "127.0.0.1"), port=int(os.getenv("UGI_PORT", "8001")),
                    allowed_origins=origins, logging_level=os.getenv("UGI_LOG_LEVEL", "INFO"))


settings = get_settings()
