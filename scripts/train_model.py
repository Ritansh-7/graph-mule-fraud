"""Train transaction ML models on PaySim data.

Usage:
    python scripts/train_model.py --dataset paysim
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.common.logging import get_logger, setup_logging
from fraud_platform.features.transaction_features import (
    engineer_paysim_features,
    get_feature_columns,
    temporal_split,
)
from fraud_platform.models.training import (
    evaluate,
    save_result,
    train_lr,
    train_rf,
    train_xgb,
)

log = get_logger(__name__)


def main() -> None:
    setup_logging()
    settings = get_settings()

    interim_path = settings.data_dir / "interim" / "paysim" / "transactions.parquet"
    if not interim_path.exists():
        raise FileNotFoundError(f"Run ingest_data.py first: {interim_path}")

    log.info("Loading canonical PaySim transactions")
    df = pd.read_parquet(interim_path)
    log.info("Loaded %d rows", len(df))

    log.info("Engineering features")
    df = engineer_paysim_features(df)
    log.info("Feature shape: %s", df.shape)

    log.info("Temporal split (train<10, val<12, test>=12) for sample data")
    train, val, test = temporal_split(df, train_end=10, val_end=12)
    log.info("Train: %d, Val: %d, Test: %d", len(train), len(val), len(test))

    log.info("Fraud rates: train %.4f, val %.4f, test %.4f",
             train["label_fraud"].mean(), val["label_fraud"].mean(), test["label_fraud"].mean())

    feat_cols = get_feature_columns(train)
    log.info("Using %d feature columns", len(feat_cols))

    X_train, y_train = train[feat_cols], train["label_fraud"]
    X_val, y_val = val[feat_cols], val["label_fraud"]
    X_test, y_test = test[feat_cols], test["label_fraud"]

    results = []
    for name, train_fn in [
        ("logistic_regression", train_lr),
        ("random_forest", train_rf),
        ("xgboost", train_xgb),
    ]:
        log.info("Training %s", name)
        res = train_fn(X_train, y_train)
        log.info("Evaluating %s", name)
        res = evaluate(res, X_val, y_val)
        log.info("%s: PR-AUC=%.4f, ROC-AUC=%.4f, Best F1=%.4f (thr=%.3f)",
                 name, res.metrics["pr_auc"], res.metrics["roc_auc"],
                 res.metrics["best_f1"], res.metrics["best_threshold"])
        results.append(res)
        out = save_result(res, settings.report_dir / "experiments" / "paysim")
        log.info("Report saved to %s", out)

    # Summary comparison
    log.info("=== Model comparison ===")
    for r in results:
        log.info("%s: PR-AUC=%.4f, ROC-AUC=%.4f, Best F1=%.4f",
                 r.model_name, r.metrics["pr_auc"], r.metrics["roc_auc"],
                 r.metrics["best_f1"])


if __name__ == "__main__":
    main()
