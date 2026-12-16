"""Write a holdout false-positive/false-negative review file for a trained model."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import joblib
import numpy as np
import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.features.transaction_features import (
    engineer_paysim_features,
    engineer_ulb_features,
    get_feature_columns,
    temporal_split,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["ulb", "paysim"], default="ulb")
    parser.add_argument(
        "--model",
        choices=["logistic_regression", "decision_tree", "random_forest", "xgboost"],
        required=True,
    )
    args = parser.parse_args()
    settings = get_settings()
    dataset = args.dataset
    source = settings.data_dir / "interim" / dataset / "transactions.parquet"
    model_path = settings.artifact_dir / "models" / dataset / f"{dataset}_{args.model}.joblib"
    report_path = settings.report_dir / "experiments" / dataset / f"{args.model}_report.json"
    frame = pd.read_parquet(source)
    frame = engineer_ulb_features(frame) if dataset == "ulb" else engineer_paysim_features(frame)
    train_end, val_end = frame.event_time.quantile([0.70, 0.85]).to_numpy(dtype=float)
    _, _, test = temporal_split(frame, train_end=train_end, val_end=val_end)
    features = get_feature_columns(frame)
    model = joblib.load(model_path)
    threshold = float(
        json.loads(report_path.read_text(encoding="utf-8"))["metrics"]["best_threshold"]
    )
    probabilities = model.predict_proba(test[features])[:, 1]
    predicted = probabilities >= threshold
    errors = test.loc[:, ["transaction_id", "event_time", "amount", "label_fraud"]].copy()
    errors["fraud_probability"] = probabilities
    errors["prediction"] = predicted.astype(int)
    errors["error_type"] = np.select(
        [
            (errors.label_fraud.astype(int) == 0) & predicted,
            (errors.label_fraud.astype(int) == 1) & ~predicted,
        ],
        ["false_positive", "false_negative"],
        default="correct",
    )
    errors = errors[errors.error_type != "correct"].sort_values(
        "fraud_probability", ascending=False
    )
    output = settings.report_dir / "experiments" / dataset / f"{args.model}_holdout_errors.csv"
    errors.to_csv(output, index=False)
    print(
        {
            "rows_reviewed": len(test),
            "false_positives": int((errors.error_type == "false_positive").sum()),
            "false_negatives": int((errors.error_type == "false_negative").sum()),
            "threshold_from_validation": threshold,
            "output": str(output),
        }
    )


if __name__ == "__main__":
    main()
