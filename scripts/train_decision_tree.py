"""Train/evaluate the requested Decision Tree baseline without editing train_model.py."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.features.transaction_features import (
    engineer_paysim_features,
    engineer_ulb_features,
    get_feature_columns,
    temporal_split,
)
from fraud_platform.models.mlops import log_experiment
from fraud_platform.models.registry import LocalModelRegistry
from fraud_platform.models.training import (
    evaluate,
    evaluate_holdout,
    save_result,
    train_decision_tree,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["ulb", "paysim"], default="ulb")
    args = parser.parse_args()
    settings = get_settings()
    path = settings.data_dir / "interim" / args.dataset / "transactions.parquet"
    if not path.exists():
        raise FileNotFoundError(path)
    frame = pd.read_parquet(path)
    frame = (
        engineer_ulb_features(frame) if args.dataset == "ulb" else engineer_paysim_features(frame)
    )
    train_end, val_end = frame.event_time.quantile([0.70, 0.85]).to_numpy(dtype=float)
    train, validation, test = temporal_split(frame, train_end=train_end, val_end=val_end)
    if min(len(train), len(validation), len(test)) == 0 or validation.label_fraud.nunique() < 2:
        raise ValueError("chronological split must contain rows and both validation classes")
    columns = get_feature_columns(train)
    result = train_decision_tree(train[columns], train.label_fraud.astype(int))
    result = evaluate(result, validation[columns], validation.label_fraud.astype(int))
    result.metrics["test"] = evaluate_holdout(
        result, test[columns], test.label_fraud.astype(int), threshold=result.best_threshold
    )
    report_path = save_result(result, settings.report_dir / "experiments" / args.dataset)
    model_dir = settings.artifact_dir / "models" / args.dataset
    run_id = log_experiment(
        result.model,
        model_name=f"{args.dataset}_decision_tree",
        metrics={
            "validation_pr_auc": result.metrics["pr_auc"],
            "test_pr_auc": result.metrics["test"]["pr_auc"],
            "threshold": result.best_threshold,
        },
        artifact_dir=model_dir,
        tracking_uri=settings.mlflow_tracking_uri,
    )
    artifact = model_dir / f"{args.dataset}_decision_tree.joblib"
    registry = LocalModelRegistry(settings.artifact_dir / "registry")
    candidate = registry.register(
        f"{args.dataset}_decision_tree",
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        artifact,
        {"pr_auc": result.metrics["pr_auc"]},
        minimum_pr_auc=0.0,
    )
    print(
        {
            "dataset": args.dataset,
            "rows": {"train": len(train), "validation": len(validation), "test": len(test)},
            "metrics": result.metrics,
            "report": str(report_path),
            "mlflow_run": run_id,
            "candidate": str(candidate),
            "status": "candidate only; not promoted",
        }
    )


if __name__ == "__main__":
    main()
