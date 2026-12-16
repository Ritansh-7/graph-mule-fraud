"""Dependency-light population stability and label-rate monitoring."""

from __future__ import annotations

import numpy as np
import pandas as pd


def population_stability_index(reference: pd.Series, current: pd.Series, bins: int = 10) -> float:
    """Compute numeric PSI using reference quantile bins; zero for constant columns."""
    ref = pd.to_numeric(reference, errors="coerce").dropna().to_numpy()
    cur = pd.to_numeric(current, errors="coerce").dropna().to_numpy()
    if len(ref) == 0 or len(cur) == 0:
        raise ValueError("reference and current samples must both contain numeric observations")
    cuts = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(cuts) < 3:
        return 0.0
    cuts[0], cuts[-1] = -np.inf, np.inf
    expected = np.histogram(ref, bins=cuts)[0] / len(ref)
    actual = np.histogram(cur, bins=cuts)[0] / len(cur)
    expected = np.clip(expected, 1e-6, None)
    actual = np.clip(actual, 1e-6, None)
    return float(np.sum((actual - expected) * np.log(actual / expected)))


def compare_frames(
    reference: pd.DataFrame, current: pd.DataFrame, columns: list[str]
) -> dict[str, dict[str, float | str]]:
    """Return PSI and a conventional monitoring band for each numeric feature."""
    result = {}
    for column in columns:
        psi = population_stability_index(reference[column], current[column])
        band = "LOW" if psi < 0.1 else "MODERATE" if psi < 0.25 else "HIGH"
        result[column] = {"psi": psi, "band": band}
    return result
