"""Model training code: LR, RF, XGBoost, and evaluation metrics."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    average_precision_score,
    precision_recall_curve,
    roc_auc_score,
    confusion_matrix,
)
from xgboost import XGBClassifier

from fraud_platform.features.transaction_features import get_feature_columns


@dataclass
class ModelResult:
    model_name: str
    model: Any
    metrics: dict = field(default_factory=dict)
    predictions: np.ndarray | None = None
    probabilities: np.ndarray | None = None
    feature_importance: dict[str, float] | None = None
    best_threshold: float = 0.5


def train_lr(X_train: pd.DataFrame, y_train: pd.Series, **kwargs) -> ModelResult:
    clf = LogisticRegression(class_weight="balanced", max_iter=1000, **kwargs)
    clf.fit(X_train, y_train)
    return ModelResult(
        model_name="logistic_regression",
        model=clf,
        feature_importance=dict(zip(X_train.columns, np.abs(clf.coef_[0]), strict=True)),
    )


def train_rf(X_train: pd.DataFrame, y_train: pd.Series, **kwargs) -> ModelResult:
    clf = RandomForestClassifier(
        n_estimators=200,
        class_weight="balanced",
        max_depth=10,
        n_jobs=-1,
        random_state=42,
        **kwargs,
    )
    clf.fit(X_train, y_train)
    return ModelResult(
        model_name="random_forest",
        model=clf,
        feature_importance=dict(zip(X_train.columns, clf.feature_importances_, strict=True)),
    )


def train_xgb(X_train: pd.DataFrame, y_train: pd.Series, **kwargs) -> ModelResult:
    pos_weight = (y_train == 0).sum() / (y_train == 1).sum() if y_train.sum() > 0 else 1.0
    clf = XGBClassifier(
        n_estimators=200,
        max_depth=6,
        learning_rate=0.1,
        subsample=0.8,
        colsample_bytree=0.8,
        scale_pos_weight=pos_weight,
        eval_metric="logloss",
        n_jobs=-1,
        random_state=42,
        **kwargs,
    )
    clf.fit(X_train, y_train)
    return ModelResult(
        model_name="xgboost",
        model=clf,
        feature_importance=dict(zip(X_train.columns, clf.feature_importances_, strict=True)),
    )


def evaluate(
    result: ModelResult,
    X_val: pd.DataFrame,
    y_val: pd.Series,
) -> ModelResult:
    prob = result.model.predict_proba(X_val)[:, 1]
    pred = (prob >= 0.5).astype(int)
    pr_auc = average_precision_score(y_val, prob)
    roc_auc = roc_auc_score(y_val, prob) if y_val.nunique() > 1 else 0.0
    cm = confusion_matrix(y_val, pred)
    tn, fp, fn, tp = cm.ravel() if cm.size == 4 else (0, 0, 0, 0)

    # Threshold tuning on validation: maximize F1
    prec, rec, thr = precision_recall_curve(y_val, prob)
    f1 = 2 * prec * rec / (prec + rec + 1e-9)
    best_idx = np.argmax(f1)
    best_threshold = thr[best_idx] if best_idx < len(thr) else 0.5
    best_f1 = f1[best_idx]

    result.probabilities = prob
    result.predictions = pred
    result.best_threshold = float(best_threshold)
    result.metrics = {
        "pr_auc": float(pr_auc),
        "roc_auc": float(roc_auc),
        "best_f1": float(best_f1),
        "best_threshold": float(best_threshold),
        "precision_at_best": float(prec[best_idx]),
        "recall_at_best": float(rec[best_idx]),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }
    return result


def _serialize(value: Any) -> Any:
    """Convert numpy/pandas types to JSON-serializable Python types."""
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, dict):
        return {k: _serialize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize(v) for v in value]
    return value


def save_result(result: ModelResult, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / f"{result.model_name}_report.json"
    payload = {
        "model_name": result.model_name,
        "metrics": _serialize(result.metrics),
        "feature_importance": _serialize(result.feature_importance),
        "best_threshold": _serialize(result.best_threshold),
    }
    with report_path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2)
    return report_path
