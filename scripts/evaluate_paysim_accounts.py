"""Predict future fraud-involved accounts from prior PaySim graph structure.

This is a transaction-label proxy experiment; PaySim has no confirmed mule labels.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from sklearn.metrics import average_precision_score, precision_score, recall_score

from fraud_platform.common.config import get_settings
from fraud_platform.graph.analytics import account_features
from fraud_platform.graph.build import build_account_graph
from fraud_platform.risk.accounts import score_accounts


def main() -> None:
    settings = get_settings()
    tx = pd.read_parquet(settings.data_dir / "interim" / "paysim" / "transactions.parquet")
    cutoff = float(tx.event_time.quantile(0.70))
    graph = build_account_graph(tx)
    features = account_features(graph, cutoff)
    future = tx[(tx.event_time >= cutoff) & tx.label_fraud.fillna(False)]
    positive = set(future.source_account.astype(str)) | set(future.dest_account.astype(str))
    predictions = score_accounts(features)
    predictions["proxy_label_future_fraud_involvement"] = predictions.account_id.isin(
        positive
    ).astype(int)
    y = predictions.proxy_label_future_fraud_involvement
    risk = predictions.account_risk
    report = {
        "dataset": "PaySim sample",
        "target": "future account involvement in a labeled fraud transaction (proxy, not mule ground truth)",
        "graph_cutoff_exclusive": cutoff,
        "future_fraud_transactions": int(len(future)),
        "accounts_scored": int(len(predictions)),
        "positive_accounts_scored": int(y.sum()),
        "average_precision": float(average_precision_score(y, risk)) if y.nunique() > 1 else 0.0,
        "precision_at_0_5": float(precision_score(y, risk >= 0.5, zero_division=0)),
        "recall_at_0_5": float(recall_score(y, risk >= 0.5, zero_division=0)),
        "note": "Account labels are derived only from future test-window transaction labels; account IDs and fraud labels are not score features.",
    }
    out = settings.report_dir / "evaluations" / "paysim_account_proxy_metrics.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
