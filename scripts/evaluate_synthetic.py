"""Measure synthetic mule and ring recovery without using labels as features."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.graph.analytics import account_features, community_assignments
from fraud_platform.graph.build import build_account_graph
from fraud_platform.risk.accounts import evaluate_mule_candidates, score_accounts
from fraud_platform.risk.evaluation import ring_recovery_metrics


def main() -> None:
    settings = get_settings()
    base = settings.data_dir / "interim" / "synthetic"
    tx = pd.read_parquet(base / "transactions.parquet")
    accounts = pd.read_parquet(base / "accounts.parquet")
    repo = build_account_graph(tx)
    cutoff = float(tx.event_time.max()) + 1
    features = account_features(repo, cutoff)
    assignments = community_assignments(repo, cutoff)
    risks = score_accounts(features)
    report = {
        "dataset": "synthetic",
        "mule_candidate_metrics": evaluate_mule_candidates(risks, accounts),
        "ring_recovery_metrics": ring_recovery_metrics(assignments, accounts),
        "note": "Synthetic labels are used only for evaluation; they are not scoring features.",
    }
    out = settings.report_dir / "evaluations" / "synthetic_graph_metrics.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
