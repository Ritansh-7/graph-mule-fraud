"""Train a leakage-conscious IEEE-CIS XGBoost baseline with mixed features."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from xgboost import XGBClassifier

from fraud_platform.common.config import get_settings
from fraud_platform.models.mlops import log_experiment
from fraud_platform.models.registry import LocalModelRegistry
from fraud_platform.models.training import ModelResult, evaluate, evaluate_holdout, save_result

CATEGORICAL_FIELDS = [
    "ProductCD",
    "card1",
    "card2",
    "card3",
    "card4",
    "card5",
    "card6",
    "addr1",
    "addr2",
    "P_emaildomain",
    "R_emaildomain",
    "DeviceType",
    "DeviceInfo",
]
NUMERIC_FIELDS = ["amount", "log_amount", "event_time"]


def features_from_frame(frame: pd.DataFrame) -> pd.DataFrame:
    attrs = pd.json_normalize(
        frame["attributes"].map(lambda item: item if isinstance(item, dict) else {})
    )
    features = pd.DataFrame(index=frame.index)
    features["amount"] = pd.to_numeric(frame.amount, errors="coerce").fillna(0).clip(lower=0)
    features["log_amount"] = np.log1p(features["amount"])
    features["event_time"] = pd.to_numeric(frame.event_time, errors="coerce").fillna(0)
    for name in CATEGORICAL_FIELDS:
        source = "tx_type" if name == "ProductCD" else name
        values = frame[source] if source == "tx_type" else attrs.get(name)
        if values is None:
            features[name] = "__MISSING__"
        else:
            features[name] = values.fillna("__MISSING__").astype(str)
    return features


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--max-rows",
        type=int,
        default=0,
        help="Deterministic sample cap; 0 uses all labeled training rows",
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--estimators", type=int, default=150)
    args = parser.parse_args()
    if args.max_rows < 0 or args.estimators < 1:
        parser.error("--max-rows must be nonnegative and --estimators must be positive")

    settings = get_settings()
    source = settings.data_dir / "interim" / "ieee-cis" / "transactions.parquet"
    if not source.is_file():
        raise FileNotFoundError("Run scripts/ingest_data.py --dataset ieee-cis first")
    frame = pd.read_parquet(source).dropna(subset=["label_fraud"])
    source_rows = len(frame)
    if args.max_rows and len(frame) > args.max_rows:
        frame = frame.sample(n=args.max_rows, random_state=args.seed)
    frame = frame.sort_values(["event_time", "transaction_id"]).reset_index(drop=True)

    train_end, val_end = frame.event_time.quantile([0.70, 0.85]).to_numpy(dtype=float)
    train_mask = frame.event_time < train_end
    validation_mask = (frame.event_time >= train_end) & (frame.event_time < val_end)
    test_mask = frame.event_time >= val_end
    if min(int(train_mask.sum()), int(validation_mask.sum()), int(test_mask.sum())) == 0:
        raise ValueError("chronological split produced an empty partition")

    X = features_from_frame(frame)
    y = frame.label_fraud.astype(int)
    preprocessor = ColumnTransformer(
        [
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore", min_frequency=25, sparse_output=True),
                CATEGORICAL_FIELDS,
            ),
            ("numeric", "passthrough", NUMERIC_FIELDS),
        ],
        sparse_threshold=1.0,
    )
    positive = int(y[train_mask].sum())
    negative = int(train_mask.sum()) - positive
    model = Pipeline(
        [
            ("features", preprocessor),
            (
                "classifier",
                XGBClassifier(
                    n_estimators=args.estimators,
                    max_depth=6,
                    learning_rate=0.08,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    scale_pos_weight=negative / max(positive, 1),
                    tree_method="hist",
                    eval_metric="aucpr",
                    n_jobs=-1,
                    random_state=args.seed,
                ),
            ),
        ]
    )
    model.fit(X.loc[train_mask], y.loc[train_mask])
    result = ModelResult("xgboost", model)
    result = evaluate(result, X.loc[validation_mask], y.loc[validation_mask])
    test_metrics = evaluate_holdout(
        result,
        X.loc[test_mask],
        y.loc[test_mask],
        threshold=result.best_threshold,
    )
    test_probability = model.predict_proba(X.loc[test_mask])[:, 1]
    test_prediction = test_probability >= result.best_threshold
    test_errors = frame.loc[test_mask, ["transaction_id", "event_time", "amount", "tx_type"]].copy()
    test_errors["true_label"] = y.loc[test_mask].to_numpy()
    test_errors["predicted_label"] = test_prediction.astype(int)
    test_errors["fraud_probability"] = test_probability
    test_errors["error_type"] = np.select(
        [
            test_errors.true_label.eq(0) & test_errors.predicted_label.eq(1),
            test_errors.true_label.eq(1) & test_errors.predicted_label.eq(0),
        ],
        ["false_positive", "false_negative"],
        default="correct",
    )
    error_path = settings.report_dir / "experiments" / "ieee-cis" / "xgboost_holdout_errors.csv"
    error_path.parent.mkdir(parents=True, exist_ok=True)
    test_errors.loc[test_errors.error_type.ne("correct")].to_csv(error_path, index=False)
    result.metrics["test"] = test_metrics
    result.metrics["dataset"] = "IEEE-CIS"
    result.metrics["source_rows"] = source_rows
    result.metrics["experiment_rows"] = len(frame)
    result.metrics["split"] = "chronological 70/15/15; validation selects threshold"
    result.metrics["cutoffs"] = {
        "train_end_exclusive": float(train_end),
        "validation_end_exclusive": float(val_end),
    }
    report_dir = settings.report_dir / "experiments" / "ieee-cis"
    report_path = save_result(result, report_dir)
    result.metrics["train_rows"] = int(train_mask.sum())
    result.metrics["validation_rows"] = int(validation_mask.sum())
    result.metrics["test_rows"] = int(test_mask.sum())
    result.metrics["holdout_error_counts"] = {
        str(key): int(value)
        for key, value in test_errors.error_type.value_counts().items()
        if key != "correct"
    }
    report_path.write_text(
        json.dumps(
            {
                "model_name": result.model_name,
                "metrics": result.metrics,
                "threshold": result.best_threshold,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    model_dir = settings.artifact_dir / "models" / "ieee-cis"
    model_dir.mkdir(parents=True, exist_ok=True)
    artifact = model_dir / "ieee_cis_xgboost.joblib"
    joblib.dump(model, artifact)
    run_id = log_experiment(
        model,
        model_name="ieee_cis_xgboost",
        metrics={
            "validation_pr_auc": result.metrics["pr_auc"],
            "test_pr_auc": test_metrics["pr_auc"],
            "threshold": result.best_threshold,
        },
        artifact_dir=model_dir,
        tracking_uri=settings.mlflow_tracking_uri,
    )
    registry = LocalModelRegistry(settings.artifact_dir / "registry")
    candidate = registry.register(
        "ieee_cis_xgboost",
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ"),
        artifact,
        {"pr_auc": result.metrics["pr_auc"]},
        minimum_pr_auc=0.0,
    )
    print(
        {
            "rows": {
                "source": source_rows,
                "experiment": len(frame),
                "train": int(train_mask.sum()),
                "validation": int(validation_mask.sum()),
                "test": int(test_mask.sum()),
            },
            "validation_metrics": result.metrics,
            "report": str(report_path),
            "mlflow_run": run_id,
            "candidate": str(candidate),
            "status": "candidate only; not promoted",
        }
    )


if __name__ == "__main__":
    main()
