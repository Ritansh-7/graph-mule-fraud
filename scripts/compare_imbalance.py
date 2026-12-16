"""Compare imbalance treatments on training-only resamples of chronological ULB data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
from imblearn.over_sampling import SMOTE, RandomOverSampler
from imblearn.under_sampling import RandomUnderSampler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_recall_curve, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from fraud_platform.common.config import get_settings
from fraud_platform.features.transaction_features import (
    engineer_ulb_features,
    get_feature_columns,
    temporal_split,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    settings = get_settings()
    frame = engineer_ulb_features(
        pd.read_parquet(settings.data_dir / "interim" / "ulb" / "transactions.parquet")
    )
    train_end, val_end = frame.event_time.quantile([0.70, 0.85]).to_numpy(dtype=float)
    train, validation, test = temporal_split(frame, train_end=train_end, val_end=val_end)
    columns = get_feature_columns(train)
    x_train, y_train = train[columns], train.label_fraud.astype(int)
    x_val, y_val = validation[columns], validation.label_fraud.astype(int)
    x_test, y_test = test[columns], test.label_fraud.astype(int)
    samplers = {
        "class_weight": None,
        "random_undersampling": RandomUnderSampler(random_state=args.seed),
        "random_oversampling": RandomOverSampler(random_state=args.seed),
        "smote_train_only": SMOTE(random_state=args.seed, k_neighbors=3),
    }
    results = {}
    for name, sampler in samplers.items():
        x_fit, y_fit = sampler.fit_resample(x_train, y_train) if sampler else (x_train, y_train)
        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(
                max_iter=1500,
                class_weight="balanced" if sampler is None else None,
                random_state=args.seed,
            ),
        )
        model.fit(x_fit, y_fit)
        val_prob = model.predict_proba(x_val)[:, 1]
        precision, recall, thresholds = precision_recall_curve(y_val, val_prob)
        f1 = 2 * precision * recall / (precision + recall + 1e-12)
        best = int(np.argmax(f1))
        threshold = float(thresholds[best]) if best < len(thresholds) else 0.5
        test_prob = model.predict_proba(x_test)[:, 1]
        results[name] = {
            "train_rows_after_sampling": int(len(y_fit)),
            "train_positive_rate_after_sampling": float(y_fit.mean()),
            "validation_pr_auc": float(average_precision_score(y_val, val_prob)),
            "validation_best_f1": float(f1[best]),
            "threshold_selected_on_validation": threshold,
            "test_pr_auc": float(average_precision_score(y_test, test_prob)),
            "test_roc_auc": float(roc_auc_score(y_test, test_prob)),
        }
    output = settings.report_dir / "experiments" / "ulb" / "imbalance_comparison.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            {
                "split": "chronological 70/15/15",
                "resampling_scope": "training partition only",
                "results": results,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
