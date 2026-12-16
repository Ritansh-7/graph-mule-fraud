"""Optional MLflow experiment/model logging with local artifact fallback."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def log_experiment(
    model: Any,
    *,
    model_name: str,
    metrics: dict,
    artifact_dir: Path,
    tracking_uri: str | None = None,
) -> str | None:
    """Save a local model and log metrics/model to MLflow if installed."""
    import joblib

    artifact_dir.mkdir(parents=True, exist_ok=True)
    model_path = artifact_dir / f"{model_name}.joblib"
    joblib.dump(model, model_path)
    try:
        import mlflow
    except ImportError:
        return None
    if tracking_uri:
        mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment("fraud-platform")
    with mlflow.start_run(run_name=model_name) as run:
        model_params_getter = getattr(model, "get_params", None)
        model_params = model_params_getter(deep=True) if model_params_getter else {}
        safe_params = {
            str(key): str(value)[:500]
            for key, value in model_params.items()
            if isinstance(value, (str, int, float, bool, type(None)))
        }
        mlflow.log_params({key[:250]: value for key, value in safe_params.items()})
        mlflow.log_metrics({k: float(v) for k, v in metrics.items() if isinstance(v, (int, float))})
        mlflow.log_artifact(str(model_path))
        tags = {
            "model_name": model_name,
            "training_timestamp_utc": datetime.now(UTC).isoformat(),
        }
        commit = os.getenv("GITHUB_SHA") or os.getenv("GIT_COMMIT")
        if commit:
            tags["git_commit"] = commit
        else:
            tags["code_version"] = "uncommitted-local"
        mlflow.set_tags(tags)
        return run.info.run_id
