import numpy as np
import pandas as pd
import pytest

from fraud_platform.models.registry import LocalModelRegistry
from fraud_platform.monitoring.drift import population_stability_index


def test_population_stability_index_detects_shift():
    reference = pd.Series(np.linspace(0, 1, 1000))
    stable = pd.Series(np.linspace(0, 1, 1000))
    shifted = pd.Series(np.linspace(2, 3, 1000))
    assert population_stability_index(reference, stable) < 0.01
    assert population_stability_index(reference, shifted) > 1.0


def test_model_registry_gates_promotion_and_rolls_back(tmp_path):
    artifact = tmp_path / "model.joblib"
    artifact.write_bytes(b"model-one")
    registry = LocalModelRegistry(tmp_path / "registry")
    registry.register("fraud", "v1", artifact, {"pr_auc": 0.8}, minimum_pr_auc=0.7)
    registry.promote("fraud", "v1")
    artifact.write_bytes(b"model-two")
    registry.register("fraud", "v2", artifact, {"pr_auc": 0.2}, minimum_pr_auc=0.7)
    with pytest.raises(ValueError, match="validation gate"):
        registry.promote("fraud", "v2")
    registry.register("fraud", "v3", artifact, {"pr_auc": 0.75}, minimum_pr_auc=0.7)
    registry.promote("fraud", "v3")
    assert registry.rollback("fraud") == "v1"
    with pytest.raises(FileExistsError, match="immutable"):
        registry.register("fraud", "v3", artifact, {"pr_auc": 0.8})


def test_model_registry_rejects_tampered_candidate(tmp_path):
    artifact = tmp_path / "model.joblib"
    artifact.write_bytes(b"trusted")
    registry = LocalModelRegistry(tmp_path / "registry")
    candidate = registry.register("fraud", "v1", artifact, {"pr_auc": 0.9})
    (candidate / "model.joblib").write_bytes(b"changed")
    with pytest.raises(ValueError, match="integrity"):
        registry.promote("fraud", "v1")
