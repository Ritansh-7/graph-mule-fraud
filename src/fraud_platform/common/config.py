"""Application configuration via pydantic-settings + YAML overlays."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Environment-driven settings. YAML configs overlay these at runtime."""

    model_config = SettingsConfigDict(
        env_prefix="FRAUD_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = Field(default=PROJECT_ROOT / "data")
    artifact_dir: Path = Field(default=PROJECT_ROOT / "artifacts")
    report_dir: Path = Field(default=PROJECT_ROOT / "reports")
    config_dir: Path = Field(default=PROJECT_ROOT / "configs")

    database_url: str = "sqlite:///./fraud_dev.db"
    mlflow_tracking_uri: str = "sqlite:///./mlflow.db"

    api_host: str = "127.0.0.1"
    api_port: int = 8000
    api_log_level: str = "INFO"

    risk_review_threshold: float = 0.5
    risk_hold_threshold: float = 0.8

    aws_region: str = "us-east-1"
    aws_profile: str | None = None

    random_seed: int = 42


def load_yaml_config(path: str | Path) -> dict[str, Any]:
    """Load a YAML config file; returns {} if missing."""
    p = Path(path)
    if not p.is_absolute():
        p = PROJECT_ROOT / p
    if not p.exists():
        return {}
    with p.open("r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


@lru_cache
def get_settings() -> Settings:
    return Settings()
