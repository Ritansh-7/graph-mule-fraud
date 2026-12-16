"""Application configuration via pydantic-settings + YAML overlays."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, SecretStr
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
    risk_graph_weight: float = 0.35
    model_path: Path | None = None
    model_threshold: float | None = None

    gmail_client_id: str | None = None
    gmail_client_secret: SecretStr | None = None
    gmail_refresh_token: SecretStr | None = None
    gmail_sender: str | None = None
    alert_email_to: str = "ritanshshrivastava6@gmail.com"

    aws_region: str = "us-east-1"
    aws_profile: str | None = None

    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: SecretStr = SecretStr("change-me")
    neo4j_database: str = "fraud"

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
    """Load YAML defaults, then let FRAUD_* environment values take precedence."""
    import os

    config = load_yaml_config("configs/application/default.yaml")
    paths = config.get("paths", {})
    risk = config.get("risk", {})
    seed = config.get("reproducibility", {}).get("random_seed", 42)

    def configured_path(value: str | Path | None, default: Path) -> Path:
        if value is None:
            return default
        path = Path(value)
        return path if path.is_absolute() else PROJECT_ROOT / path

    defaults = {
        "data_dir": configured_path(
            os.getenv("FRAUD_DATA_DIR", paths.get("data_dir")), PROJECT_ROOT / "data"
        ),
        "artifact_dir": configured_path(
            os.getenv("FRAUD_ARTIFACT_DIR", paths.get("artifact_dir")), PROJECT_ROOT / "artifacts"
        ),
        "report_dir": configured_path(
            os.getenv("FRAUD_REPORT_DIR", paths.get("report_dir")), PROJECT_ROOT / "reports"
        ),
        "risk_review_threshold": float(
            os.getenv("FRAUD_RISK_REVIEW_THRESHOLD", risk.get("review_threshold", 0.5))
        ),
        "risk_hold_threshold": float(
            os.getenv("FRAUD_RISK_HOLD_THRESHOLD", risk.get("hold_threshold", 0.8))
        ),
        "risk_graph_weight": float(
            os.getenv("FRAUD_RISK_GRAPH_WEIGHT", risk.get("graph_weight", 0.35))
        ),
        "random_seed": int(os.getenv("FRAUD_RANDOM_SEED", seed)),
    }
    return Settings(**defaults)
