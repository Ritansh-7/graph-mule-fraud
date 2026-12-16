"""Synthetic-only recovery metrics for ring detection."""

from __future__ import annotations

import pandas as pd


def ring_recovery_metrics(
    assignments: pd.DataFrame, accounts: pd.DataFrame
) -> dict[str, float | int]:
    """Pairwise precision/recall of community co-membership against ring labels."""
    joined = accounts[["account_id", "fraud_ring_id"]].merge(
        assignments[["account_id", "community_id"]], on="account_id", how="inner"
    )
    ids = joined.account_id.tolist()
    truth = joined.fraud_ring_id.fillna("").astype(str).tolist()
    communities = joined.community_id.astype(str).tolist()
    tp = fp = fn = 0
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            same_ring = bool(truth[i]) and truth[i] == truth[j]
            same_community = communities[i] == communities[j]
            tp += int(same_ring and same_community)
            fp += int(not same_ring and same_community)
            fn += int(same_ring and not same_community)
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    return {
        "accounts_evaluated": len(joined),
        "true_positive_pairs": tp,
        "precision": precision,
        "recall": recall,
        "f1": 2 * precision * recall / max(precision + recall, 1e-12),
    }
