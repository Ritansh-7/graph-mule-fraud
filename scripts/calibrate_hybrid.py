"""Fit optional hybrid-score isotonic calibration from a held-out validation Parquet.

Required columns: transaction_probability, source_account_risk,
destination_account_risk, community_risk, label_fraud. Never pass test rows.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import joblib
import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.risk.hybrid import HybridRiskEngine


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--validation", type=Path, required=True)
    args = parser.parse_args()
    data = pd.read_parquet(args.validation)
    columns = [
        "transaction_probability",
        "source_account_risk",
        "destination_account_risk",
        "community_risk",
        "label_fraud",
    ]
    missing = set(columns) - set(data.columns)
    if missing:
        raise ValueError(f"Validation data is missing columns: {sorted(missing)}")
    settings = get_settings()
    graph = data[["source_account_risk", "destination_account_risk", "community_risk"]].max(axis=1)
    raw = (
        1 - settings.risk_graph_weight
    ) * data.transaction_probability + settings.risk_graph_weight * graph
    engine = HybridRiskEngine(
        settings.risk_review_threshold,
        settings.risk_hold_threshold,
        graph_weight=settings.risk_graph_weight,
    )
    engine.fit_calibrator(raw.astype(float).tolist(), data.label_fraud.astype(int).tolist())
    output = settings.artifact_dir / "calibration" / "hybrid_isotonic.joblib"
    output.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(engine.calibrator, output)
    print(f"Saved validation-fitted calibrator: {output} ({len(data)} rows)")


if __name__ == "__main__":
    main()
