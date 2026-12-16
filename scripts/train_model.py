"""Train independent transaction baselines on PaySim or ULB canonical data.

Usage:
    python scripts/train_model.py --dataset paysim
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.common.logging import get_logger, setup_logging
from fraud_platform.features.transaction_features import (
    engineer_paysim_features,
    engineer_ulb_features,
    get_feature_columns,
    temporal_split,
)
from fraud_platform.models.training import (
    evaluate,
    evaluate_holdout,
    save_result,
    train_isolation_forest,
    train_lr,
    train_rf,
    train_xgb,
)

log = get_logger(__name__)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["paysim", "ulb"], default="paysim")
    args = parser.parse_args()
    setup_logging()
    settings = get_settings()

    dataset = args.dataset
    interim_path = settings.data_dir / "interim" / dataset / "transactions.parquet"
    if not interim_path.exists():
        raise FileNotFoundError(f"Run ingest_data.py first: {interim_path}")

    log.info("Loading canonical %s transactions", dataset)
    df = pd.read_parquet(interim_path)
    log.info("Loaded %d rows", len(df))

    log.info("Engineering features")
    df = engineer_paysim_features(df) if dataset == "paysim" else engineer_ulb_features(df)
    log.info("Feature shape: %s", df.shape)

    train_end = float(df.event_time.quantile(0.70))
    val_end = float(df.event_time.quantile(0.85))
    if not train_end < val_end:
        raise ValueError(
            "Not enough distinct event times for chronological train/validation/test splits"
        )
    log.info(
        "Chronological split: train < %.1f, validation < %.1f, test >= %.1f",
        train_end,
        val_end,
        val_end,
    )
    train, val, test = temporal_split(df, train_end=train_end, val_end=val_end)
    log.info("Train: %d, Val: %d, Test: %d", len(train), len(val), len(test))
    if min(len(train), len(val), len(test)) == 0:
        raise ValueError("A temporal split is empty; provide more event-time coverage")
    if train["label_fraud"].nunique() < 2 or val["label_fraud"].nunique() < 2:
        raise ValueError("Train and validation partitions must each contain both fraud classes")

    log.info(
        "Fraud rates: train %.4f, val %.4f, test %.4f",
        train["label_fraud"].mean(),
        val["label_fraud"].mean(),
        test["label_fraud"].mean(),
    )

    feat_cols = get_feature_columns(train)
    log.info("Using %d feature columns", len(feat_cols))

    X_train, y_train = train[feat_cols], train["label_fraud"].astype(int)
    X_val, y_val = val[feat_cols], val["label_fraud"]
    X_test, y_test = test[feat_cols], test["label_fraud"].astype(int)
    results = []
    for name, train_fn in [
        ("logistic_regression", train_lr),
        ("random_forest", train_rf),
        ("xgboost", train_xgb),
        ("isolation_forest", train_isolation_forest),
    ]:
        log.info("Training %s", name)
        res = train_fn(X_train, y_train)
        log.info("Evaluating %s", name)
        res = evaluate(res, X_val, y_val)
        test_metrics = evaluate_holdout(res, X_test, y_test, threshold=res.best_threshold)
        res.metrics["test"] = test_metrics
        log.info(
            "%s: PR-AUC=%.4f, ROC-AUC=%.4f, Best F1=%.4f (thr=%.3f)",
            name,
            res.metrics["pr_auc"],
            res.metrics["roc_auc"],
            res.metrics["best_f1"],
            res.metrics["best_threshold"],
        )
        results.append(res)
        out = save_result(res, settings.report_dir / "experiments" / dataset)
        log.info("Report saved to %s", out)
        from fraud_platform.models.mlops import log_experiment

        run_id = log_experiment(
            res.model,
            model_name=f"{dataset}_{name}",
            metrics={
                **res.metrics,
                **{f"test_{k}": v for k, v in test_metrics.items() if isinstance(v, (int, float))},
            },
            artifact_dir=settings.artifact_dir / "models" / dataset,
            tracking_uri=settings.mlflow_tracking_uri,
        )
        log.info("Model artifact saved; MLflow run=%s", run_id or "not installed")
        from fraud_platform.models.registry import LocalModelRegistry

        model_path = settings.artifact_dir / "models" / dataset / f"{dataset}_{name}.joblib"
        version = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        registry = LocalModelRegistry(settings.artifact_dir / "registry")
        candidate = registry.register(
            name=f"{dataset}_{name}",
            version=version,
            artifact=model_path,
            metrics={"pr_auc": res.metrics["pr_auc"]},
            minimum_pr_auc=0.0,
        )
        log.info("Registered candidate (not promoted): %s", candidate)

    # Summary comparison
    log.info("=== Model comparison ===")
    for r in results:
        log.info(
            "%s: PR-AUC=%.4f, ROC-AUC=%.4f, Best F1=%.4f",
            r.model_name,
            r.metrics["pr_auc"],
            r.metrics["roc_auc"],
            r.metrics["best_f1"],
        )


if __name__ == "__main__":
    main()
