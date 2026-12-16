"""Integrity-checked local sklearn model bundle loading and inference."""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import pandas as pd


@dataclass
class ModelBundle:
    model: Any
    metadata: dict
    artifact_path: Path

    @classmethod
    def load(cls, artifact_path: Path, *, threshold_override: float | None = None) -> ModelBundle:
        artifact_path = artifact_path.expanduser().resolve()
        metadata_path = artifact_path.with_suffix(".json")
        if not artifact_path.is_file() or not metadata_path.is_file():
            raise FileNotFoundError("model artifact and matching JSON metadata are both required")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        digest = hashlib.sha256(artifact_path.read_bytes()).hexdigest()
        if digest != metadata.get("sha256"):
            raise ValueError("model artifact SHA-256 does not match its metadata")
        if not metadata.get("feature_columns"):
            raise ValueError("model metadata has no feature_columns")
        if not 0 <= float(metadata.get("threshold", -1)) <= 1:
            raise ValueError("model metadata threshold must be in [0, 1]")
        if threshold_override is not None:
            if not 0 <= threshold_override <= 1:
                raise ValueError("threshold override must be in [0, 1]")
            metadata["threshold"] = float(threshold_override)
        model = joblib.load(artifact_path)
        if not callable(getattr(model, "predict_proba", None)):
            raise ValueError("serving requires a classifier that exposes predict_proba")
        return cls(model=model, metadata=metadata, artifact_path=artifact_path)

    @property
    def model_version(self) -> str:
        return str(self.metadata["model_version"])

    @property
    def threshold(self) -> float:
        return float(self.metadata["threshold"])

    def predict_probability(self, features: dict[str, float | str | None]) -> float:
        expected = list(self.metadata["feature_columns"])
        transform = self.metadata.get("input_transform")
        if transform == "ieee_cis_transaction":
            categories = list(self.metadata.get("categorical_fields", []))
            allowed = set(categories) | {"amount", "event_time"}
            extra = set(features) - allowed
            if extra:
                raise ValueError(f"unexpected IEEE-CIS feature keys: {sorted(extra)}")
            if "amount" not in features or "event_time" not in features:
                raise ValueError("IEEE-CIS inference requires amount and event_time")
            amount = float(features["amount"])
            event_time = float(features["event_time"])
            if amount < 0 or event_time < 0:
                raise ValueError("IEEE-CIS amount and event_time must be nonnegative")
            features = {
                "amount": amount,
                "log_amount": math.log1p(amount),
                "event_time": event_time,
                **{
                    field: "__MISSING__" if features.get(field) is None else str(features[field])
                    for field in categories
                },
            }
        elif transform == "ulb_credit_card":
            raw_expected = ["Time", *[f"V{i}" for i in range(1, 29)], "Amount"]
            missing = set(raw_expected) - set(features)
            extra = set(features) - set(raw_expected)
            if missing or extra:
                raise ValueError(
                    f"feature keys mismatch; missing={sorted(missing)}, unexpected={sorted(extra)}"
                )
            amount = float(features["Amount"])
            if amount < 0:
                raise ValueError("Amount must be nonnegative")
            features = {
                "event_time": float(features["Time"]),
                "amount": amount,
                "log_amount": math.log1p(max(amount, 0.0)),
                **{f"V{i}": float(features[f"V{i}"]) for i in range(1, 29)},
            }
        missing = set(expected) - set(features)
        extra = set(features) - set(expected)
        if missing or extra:
            raise ValueError(
                f"feature keys mismatch; missing={sorted(missing)}, unexpected={sorted(extra)}"
            )
        if transform == "ieee_cis_transaction":
            numeric_fields = set(
                self.metadata.get("numeric_fields", ["amount", "log_amount", "event_time"])
            )
            values = []
            for name in expected:
                value = features[name]
                if name in numeric_fields:
                    number = float(value)
                    if not math.isfinite(number):
                        raise ValueError("numeric feature values must be finite")
                    values.append(number)
                else:
                    values.append(str(value))
        else:
            values = [float(features[name]) for name in expected]
            if not all(math.isfinite(value) for value in values):
                raise ValueError("feature values must be finite numbers")
        frame = pd.DataFrame([values], columns=expected)
        probability = float(self.model.predict_proba(frame)[0, 1])
        if not math.isfinite(probability) or not 0 <= probability <= 1:
            raise ValueError("classifier returned an invalid probability")
        return probability
