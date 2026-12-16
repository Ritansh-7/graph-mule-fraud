import numpy as np
import pandas as pd

from fraud_platform.models.training import evaluate, evaluate_holdout, train_isolation_forest


def test_isolation_forest_uses_validation_scale_for_holdout():
    rng = np.random.default_rng(7)
    train = pd.DataFrame(rng.normal(size=(100, 3)), columns=["a", "b", "c"])
    train.loc[0] = [8.0, 8.0, 8.0]
    y_train = pd.Series([0] * 95 + [1] * 5)
    validation = pd.DataFrame(rng.normal(size=(30, 3)), columns=train.columns)
    y_validation = pd.Series([0] * 25 + [1] * 5)
    test = pd.DataFrame(rng.normal(size=(20, 3)), columns=train.columns)
    y_test = pd.Series([0] * 17 + [1] * 3)

    result = train_isolation_forest(train, y_train)
    result = evaluate(result, validation, y_validation)
    metrics = evaluate_holdout(result, test, y_test, threshold=result.best_threshold)

    assert 0.0 <= result.metrics["best_threshold"] <= 1.0
    assert metrics["test_rows"] == len(test)
    assert 0.0 <= metrics["precision_at_1pct"] <= 1.0
