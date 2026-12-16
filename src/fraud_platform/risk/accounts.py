"""Behavioural mule-candidate scoring from unsupervised account signals."""

from __future__ import annotations

import numpy as np
import pandas as pd

# Saturating scales keep one very large hub from dominating every other signal.
_FAN_IN_SCALE = 5.0
_FAN_OUT_SCALE = 3.0
_ACTIVITY_SCALE = 8.0
# Log-distance width around a turnover ratio of 1.0 (balanced in/out flow).
_TURNOVER_LOG_SPREAD = 0.5


def _column(data: pd.DataFrame, name: str) -> pd.Series:
    if name not in data:
        return pd.Series(0.0, index=data.index)
    return pd.to_numeric(data[name], errors="coerce").fillna(0.0)


def _saturate(values: pd.Series | np.ndarray, scale: float) -> np.ndarray:
    clipped = np.clip(np.asarray(values, dtype=float), 0.0, None)
    return 1.0 - np.exp(-clipped / scale)


def score_accounts(features: pd.DataFrame) -> pd.DataFrame:
    """Produce transparent 0..1 account risk and reason codes.

    These are investigation candidates, not confirmed mule labels. All signals
    are continuous and label-free, so accounts with different topology get
    different scores even on one-sided datasets (for example PaySim, where an
    account only sends or only receives). The raw evidence is scaled by the
    strongest account in the cohort, so the top candidates reach 1.0 and the
    thresholds 0.5 (MEDIUM) and 0.8 (HIGH) stay meaningful.
    """
    columns = ["account_id", "cutoff", "account_risk", "reason_codes"]
    if features.empty:
        return pd.DataFrame(columns=columns)

    data = features.reset_index(drop=True)
    in_degree = _column(data, "in_degree")
    out_degree = _column(data, "out_degree")
    fan_in = _column(data, "fan_in")
    fan_out = _column(data, "fan_out")
    in_amount = _column(data, "in_amount")
    out_amount = _column(data, "out_amount")
    pagerank = _column(data, "pagerank")

    fan_in_signal = _saturate(fan_in, _FAN_IN_SCALE)
    fan_out_signal = _saturate(fan_out, _FAN_OUT_SCALE)
    activity_signal = _saturate(in_degree + out_degree, _ACTIVITY_SCALE)

    has_both_sides = (in_amount > 0) & (out_amount > 0)
    ratio = pd.Series(np.nan, index=data.index)
    ratio[has_both_sides] = out_amount[has_both_sides] / in_amount[has_both_sides]
    log_ratio = np.log(ratio.clip(1e-9, 1e9))
    turnover_signal = np.where(
        np.isfinite(log_ratio),
        np.exp(-(np.asarray(log_ratio) ** 2) / (2.0 * _TURNOVER_LOG_SPREAD**2)),
        0.0,
    )

    max_pagerank = float(pagerank.max())
    centrality_signal = pagerank / max_pagerank if max_pagerank > 0 else pagerank * 0.0

    evidence = (
        0.30 * fan_in_signal
        + 0.30 * fan_out_signal
        + 0.15 * activity_signal
        + 0.15 * turnover_signal
        + 0.10 * centrality_signal.to_numpy()
    )
    evidence_series = pd.Series(evidence, index=data.index)
    # Scale by the strongest account so the top candidate reaches 1.0 and
    # every account keeps its own continuous score (no large tie plateau).
    cap = float(evidence_series.max())
    if not np.isfinite(cap) or cap <= 0:
        risk = evidence_series * 0.0
    else:
        risk = (evidence_series / cap).clip(0.0, 1.0)

    degree = in_degree + out_degree
    rapid = has_both_sides & ratio.between(0.75, 1.25)

    rows = []
    for position, row in enumerate(data.to_dict(orient="records")):
        reasons: list[str] = []
        if fan_in.iat[position] >= 5:
            reasons.append("HIGH_FAN_IN")
        if fan_out.iat[position] >= 5:
            reasons.append("HIGH_FAN_OUT")
        if bool(rapid.iat[position]):
            reasons.append("RAPID_FUND_REDISTRIBUTION")
        if degree.iat[position] >= 10:
            reasons.append("HIGH_TRANSACTION_ACTIVITY")
        rows.append(
            {
                "account_id": row["account_id"],
                "cutoff": row["cutoff"],
                "account_risk": float(risk.iat[position]),
                "reason_codes": reasons,
            }
        )
    return pd.DataFrame(rows, columns=columns)


def fuse_hybrid_account_risk(
    graph_scores: pd.DataFrame,
    ml_probabilities: pd.Series,
    community_scores: dict[str, float],
    account_communities: dict[str, str],
    *,
    graph_weight: float = 0.35,
    review_threshold: float = 0.5,
) -> pd.DataFrame:
    """Fuse the ML transaction score with graph risk using the hybrid formula.

    risk = (1 - graph_weight) * ml_probability + graph_weight * graph_risk
    graph_risk = max(account heuristic risk, community risk)
    ml_probability is the highest ML fraud probability among the account's
    transactions (0 when the account has no scored transaction).
    """
    if not 0 <= graph_weight <= 1:
        raise ValueError("graph_weight must be in [0, 1]")
    fused = graph_scores.copy()
    account_ids = fused["account_id"].astype(str)
    ml_values = account_ids.map(ml_probabilities).fillna(0.0).astype(float).clip(0.0, 1.0)
    community_values = (
        account_ids.map(account_communities)
        .map(community_scores)
        .fillna(0.0)
        .astype(float)
        .clip(0.0, 1.0)
    )
    graph_risk = np.maximum(fused["account_risk"].astype(float), community_values)
    fused["ml_probability"] = ml_values
    fused["graph_risk"] = graph_risk
    fused["account_risk"] = ((1.0 - graph_weight) * ml_values + graph_weight * graph_risk).clip(
        0.0, 1.0
    )
    fused["reason_codes"] = [
        list(
            dict.fromkeys(
                [
                    *list(codes),
                    *(
                        ["ELEVATED_TRANSACTION_MODEL_SCORE"]
                        if float(prob) >= review_threshold
                        else []
                    ),
                ]
            )
        )
        for codes, prob in zip(fused["reason_codes"], ml_values, strict=True)
    ]
    return fused


def evaluate_mule_candidates(predictions: pd.DataFrame, accounts: pd.DataFrame) -> dict[str, float]:
    """Evaluate synthetic/account proxy predictions; labels must never enter scoring."""
    from sklearn.metrics import average_precision_score, precision_score, recall_score

    joined = accounts[["account_id", "is_mule_account"]].merge(predictions, on="account_id")
    if joined.empty or joined["is_mule_account"].nunique() < 2:
        return {"average_precision": 0.0, "precision_at_threshold": 0.0, "recall_at_threshold": 0.0}
    y = joined.is_mule_account.astype(int)
    score = joined.account_risk.astype(float)
    pred = score >= 0.5
    return {
        "average_precision": float(average_precision_score(y, score)),
        "precision_at_threshold": float(precision_score(y, pred, zero_division=0)),
        "recall_at_threshold": float(recall_score(y, pred, zero_division=0)),
    }
