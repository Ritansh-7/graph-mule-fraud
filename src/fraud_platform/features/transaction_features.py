"""Transaction feature engineering for PaySim.

All features are leak-safe: they use only historical information and never
include identifiers (nameOrig/nameDest) or leakage fields (isFlaggedFraud).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def engineer_paysim_features(canonical: pd.DataFrame) -> pd.DataFrame:
    """Return a DataFrame with transaction-level features plus labels.

    Excludes graph identifiers; balances are preserved from attributes.
    Features are computed temporally (shift-based) to avoid leakage.
    """
    df = canonical.copy()
    # Extract balances from attributes dict
    df["oldbalanceOrg"] = df["attributes"].apply(lambda d: d.get("oldbalanceOrg", 0))
    df["newbalanceOrig"] = df["attributes"].apply(lambda d: d.get("newbalanceOrig", 0))
    df["oldbalanceDest"] = df["attributes"].apply(lambda d: d.get("oldbalanceDest", 0))
    df["newbalanceDest"] = df["attributes"].apply(lambda d: d.get("newbalanceDest", 0))

    # Sort by event_time (step) for temporal features
    df = df.sort_values("event_time").reset_index(drop=True)

    # Transaction-level features
    df["log_amount"] = np.log1p(df["amount"].clip(lower=0))
    df["amount_ratio_orig"] = df["amount"] / (df["oldbalanceOrg"] + 1e-6)
    df["balance_change_orig"] = df["newbalanceOrig"] - df["oldbalanceOrg"]
    df["balance_change_dest"] = df["newbalanceDest"] - df["oldbalanceDest"]
    df["dest_balance_positive"] = (df["newbalanceDest"] > 0).astype(int)

    # Type encoding (one-hot; pandas get_dummies for simplicity)
    type_dummies = pd.get_dummies(df["tx_type"], prefix="type", dtype=int)
    df = pd.concat([df, type_dummies], axis=1)

    # Historical activity as of the beginning of this step. All rows sharing a
    # timestamp receive the same value; no same-step or future transaction leaks.
    df["step"] = df["event_time"].astype(int)
    keys = pd.MultiIndex.from_frame(df[["source_account", "step"]])
    orig_counts = df.groupby(["source_account", "step"], sort=True)["transaction_id"].size()
    orig_prior = orig_counts.groupby(level=0).cumsum().groupby(level=0).shift(1).fillna(0)
    df["tx_per_step_orig"] = orig_prior.reindex(keys).to_numpy(dtype=float)
    keys = pd.MultiIndex.from_frame(df[["dest_account", "step"]])
    dest_counts = df.groupby(["dest_account", "step"], sort=True)["transaction_id"].size()
    dest_prior = dest_counts.groupby(level=0).cumsum().groupby(level=0).shift(1).fillna(0)
    df["tx_per_step_dest"] = dest_prior.reindex(keys).to_numpy(dtype=float)

    # Ensure label columns are preserved but not in feature list
    return df


def engineer_ulb_features(canonical: pd.DataFrame) -> pd.DataFrame:
    """Create independent tabular features for ULB; never infer graph identities."""
    df = canonical.copy()
    attributes = pd.json_normalize(df["attributes"].map(lambda x: x if isinstance(x, dict) else {}))
    attributes = attributes.drop(columns=["Time", "Amount"], errors="ignore")
    attributes.index = df.index
    df = pd.concat([df, attributes], axis=1)
    df["log_amount"] = np.log1p(df["amount"].clip(lower=0))
    return df


def get_feature_columns(df: pd.DataFrame) -> list[str]:
    """Return columns to use as model features (excludes labels, identifiers, and non-numeric)."""
    label_cols = {
        "transaction_id",
        "source_dataset",
        "source_account",
        "dest_account",
        "attributes",
        "label_fraud",
        "is_fraud_transaction",
        "label_mule",
        "is_mule_account",
        "fraud_ring_id",
        "entity_role",
        "scenario_id",
        "is_simulated",
        "tx_type",
        "currency",
    }
    numeric_cols = [c for c in df.columns if df[c].dtype.kind in {"i", "u", "f", "b"}]
    return [c for c in numeric_cols if c not in label_cols]


def temporal_split(
    df: pd.DataFrame, step_col: str = "event_time", train_end: int = 500, val_end: int = 620
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Chronological train/validation/test split on step."""
    train = df[df[step_col] < train_end].copy()
    val = df[(df[step_col] >= train_end) & (df[step_col] < val_end)].copy()
    test = df[df[step_col] >= val_end].copy()
    return train, val, test
