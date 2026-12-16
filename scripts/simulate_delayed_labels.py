"""Simulate delayed fraud labels on the chronological ULB holdout partition."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import joblib
import pandas as pd
from sklearn.metrics import average_precision_score, confusion_matrix, precision_score, recall_score

from fraud_platform.common.config import get_settings
from fraud_platform.features.transaction_features import (
    engineer_ulb_features,
    get_feature_columns,
    temporal_split,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay-seconds", type=float, default=3600)
    parser.add_argument(
        "--model",
        choices=["xgboost", "random_forest", "logistic_regression", "decision_tree"],
        default="xgboost",
    )
    args = parser.parse_args()
    if args.delay_seconds < 0:
        raise ValueError("delay-seconds must be nonnegative")
    settings = get_settings()
    canonical = pd.read_parquet(settings.data_dir / "interim" / "ulb" / "transactions.parquet")
    features = engineer_ulb_features(canonical)
    train_end, val_end = features.event_time.quantile([0.70, 0.85]).to_numpy(dtype=float)
    _, _, test = temporal_split(features, train_end=train_end, val_end=val_end)
    columns = get_feature_columns(features)
    model_path = settings.artifact_dir / "models" / "ulb" / f"ulb_{args.model}.joblib"
    report_path = settings.report_dir / "experiments" / "ulb" / f"{args.model}_report.json"
    model = joblib.load(model_path)
    threshold = float(
        json.loads(report_path.read_text(encoding="utf-8"))["metrics"]["best_threshold"]
    )
    scores = model.predict_proba(test[columns])[:, 1]
    as_of = float(test.event_time.max())
    available = test.event_time <= as_of - args.delay_seconds
    labels = test.loc[available, "label_fraud"].astype(int)
    predictions = scores[available.to_numpy()] >= threshold
    tn, fp, fn, tp = confusion_matrix(labels, predictions, labels=[0, 1]).ravel()
    result = {
        "simulation": True,
        "dataset": "ULB held-out chronological records",
        "model": args.model,
        "as_of_relative_time": as_of,
        "label_delay_seconds": args.delay_seconds,
        "available_labeled_rows": int(available.sum()),
        "pending_label_rows": int((~available).sum()),
        "fraud_labels_available": int(labels.sum()),
        "threshold_from_validation": threshold,
        "pr_auc_on_available_delayed_labels": float(
            average_precision_score(labels, scores[available.to_numpy()])
        ),
        "precision": float(precision_score(labels, predictions, zero_division=0)),
        "recall": float(recall_score(labels, predictions, zero_division=0)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "note": "Historical-label simulation only; this is not live production performance monitoring.",
    }
    output = settings.report_dir / "monitoring" / "ulb_delayed_label_simulation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
