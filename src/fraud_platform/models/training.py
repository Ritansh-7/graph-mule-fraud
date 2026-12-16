"""Model training code: LR, RF, XGBoost, and evaluation metrics."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
    precision_score,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier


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
    clf = make_pipeline(
        StandardScaler(),
        LogisticRegression(class_weight="balanced", max_iter=3000, **kwargs),
    )
    clf.fit(X_train, y_train)
    return ModelResult(
        model_name="logistic_regression",
        model=clf,
        feature_importance=dict(zip(X_train.columns, np.abs(clf[-1].coef_[0]), strict=True)),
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


def train_decision_tree(X_train: pd.DataFrame, y_train: pd.Series, **kwargs) -> ModelResult:
    clf = DecisionTreeClassifier(
        class_weight="balanced",
        max_depth=8,
        min_samples_leaf=10,
        random_state=42,
        **kwargs,
    )
    clf.fit(X_train, y_train)
    return ModelResult(
        model_name="decision_tree",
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


def train_isolation_forest(
    X_train: pd.DataFrame,
    y_train: pd.Series,
    *,
    contamination: float | str = "auto",
) -> ModelResult:
    """Fit an unsupervised anomaly baseline using only the training window.

    The model's negative decision function is a ranking score, not a calibrated
    fraud probability. Validation thresholding is performed by ``evaluate``.
    """
    clf = IsolationForest(
        n_estimators=200,
        contamination=contamination,
        random_state=42,
        n_jobs=-1,
    )
    clf.fit(X_train)
    return ModelResult(model_name="isolation_forest", model=clf)


def evaluate(
    result: ModelResult,
    X_val: pd.DataFrame,
    y_val: pd.Series,
) -> ModelResult:
    if isinstance(result.model, IsolationForest):
        # Convert anomaly scores to a [0, 1] ranking scale for shared metrics.
        raw_score = -result.model.decision_function(X_val)
        low, high = float(raw_score.min()), float(raw_score.max())
        prob = (raw_score - low) / (high - low) if high > low else np.zeros(len(raw_score))
    else:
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
        "threshold_tradeoffs": threshold_tradeoffs(y_val.to_numpy(), prob),
        "precision_at_recall_0_80": precision_at_recall(y_val.to_numpy(), prob, 0.80),
        "recall_at_precision_0_90": recall_at_precision(y_val.to_numpy(), prob, 0.90),
    }
    if isinstance(result.model, IsolationForest):
        result.metrics["anomaly_score_min"] = low
        result.metrics["anomaly_score_max"] = high
    return result


def evaluate_holdout(
    result: ModelResult,
    X_test: pd.DataFrame,
    y_test: pd.Series,
    *,
    threshold: float,
    k_fraction: float = 0.01,
) -> dict[str, float | int]:
    """Evaluate once on the untouched test partition using a validation-picked threshold."""
    if isinstance(result.model, IsolationForest):
        raw_score = -result.model.decision_function(X_test)
        low = float(result.metrics["anomaly_score_min"])
        high = float(result.metrics["anomaly_score_max"])
        prob = (raw_score - low) / (high - low) if high > low else np.zeros(len(raw_score))
    else:
        prob = result.model.predict_proba(X_test)[:, 1]
    pred = prob >= threshold
    tn, fp, fn, tp = confusion_matrix(y_test, pred, labels=[0, 1]).ravel()
    precision = float(precision_score(y_test, pred, zero_division=0))
    recall = float(np.asarray(y_test)[pred].sum() / max(int(np.asarray(y_test).sum()), 1))
    k = max(1, int(len(prob) * k_fraction))
    top_idx = np.argsort(prob)[-k:]
    return {
        "pr_auc": float(average_precision_score(y_test, prob)),
        "roc_auc": float(roc_auc_score(y_test, prob)) if y_test.nunique() > 1 else 0.0,
        "precision": precision,
        "recall": recall,
        "f1": float(2 * precision * recall / (precision + recall)) if precision + recall else 0.0,
        "false_positive_rate": float(fp / max(tn + fp, 1)),
        "false_negative_rate": float(fn / max(fn + tp, 1)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
        "precision_at_1pct": float(y_test.iloc[top_idx].mean()) if len(y_test) else 0.0,
        "threshold_from_validation": float(threshold),
        "test_rows": int(len(y_test)),
    }


def threshold_tradeoffs(
    labels: np.ndarray,
    scores: np.ndarray,
    thresholds: tuple[float, ...] = (0.1, 0.25, 0.5, 0.75, 0.9),
) -> list[dict[str, float]]:
    """Summarize validation operating points without selecting on test data."""
    labels = np.asarray(labels).astype(int)
    records = []
    for threshold in thresholds:
        pred = scores >= threshold
        tp = int(np.sum((labels == 1) & pred))
        fp = int(np.sum((labels == 0) & pred))
        fn = int(np.sum((labels == 1) & ~pred))
        tn = int(np.sum((labels == 0) & ~pred))
        records.append(
            {
                "threshold": threshold,
                "precision": tp / max(tp + fp, 1),
                "recall": tp / max(tp + fn, 1),
                "false_positive_rate": fp / max(fp + tn, 1),
                "false_negative_rate": fn / max(fn + tp, 1),
            }
        )
    return records


def precision_at_recall(labels: np.ndarray, scores: np.ndarray, target_recall: float) -> float:
    from sklearn.metrics import precision_recall_curve

    precision, recall, _ = precision_recall_curve(labels, scores)
    eligible = precision[recall >= target_recall]
    return float(eligible.max()) if len(eligible) else 0.0


def recall_at_precision(labels: np.ndarray, scores: np.ndarray, target_precision: float) -> float:
    from sklearn.metrics import precision_recall_curve

    precision, recall, _ = precision_recall_curve(labels, scores)
    eligible = recall[precision >= target_precision]
    return float(eligible.max()) if len(eligible) else 0.0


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
