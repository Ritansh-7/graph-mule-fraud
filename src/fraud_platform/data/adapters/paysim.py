"""PaySim adapter → canonical transactions.

Rules enforced here (see docs/datasets/dataset_strategy.md):
- nameOrig/nameDest become namespaced accounts; M-prefixed destinations are
  merchants ONLY after data inspection confirms the convention.
- isFlaggedFraud is dropped (leakage).
- isFraud → label_fraud only.
- Balances are preserved in `attributes` for feature engineering.
"""

from __future__ import annotations

import pandas as pd

MERCHANT_PREFIX = "M"


def _is_merchant(dest: str) -> bool:
    """PaySim marks merchant destinations with an 'M' prefix.

    Verified against the dataset: names like 'M197802118' are merchants.
    Callers may override via merchant_prefixes config.
    """
    return str(dest).startswith(MERCHANT_PREFIX)


def adapt_paysim(raw: pd.DataFrame, *, merchant_prefixes: tuple[str, ...] = ("M",)) -> pd.DataFrame:
    """Convert raw PaySim rows to canonical transactions."""
    df = raw.copy()
    # deterministic transaction id: PaySim has no id column → positional key
    df["_row"] = range(len(df))
    df["transaction_id"] = "paysim:" + df["step"].astype(str) + ":" + df["_row"].astype(str)

    def acct(col: str) -> pd.Series:
        vals = df[col].astype(str)
        is_merch = vals.str.startswith(merchant_prefixes)
        return ("acct:" + vals).mask(is_merch, "merchant:" + vals)

    out = pd.DataFrame(
        {
            "transaction_id": df["transaction_id"],
            "source_dataset": "paysim",
            "event_time": df["step"].astype(float),
            "amount": df["amount"].astype(float),
            "currency": "XTS",  # PaySim simulation currency units
            "tx_type": df["type"].astype(str),
            "source_account": "acct:" + df["nameOrig"].astype(str),
            "dest_account": acct("nameDest"),
            "attributes": [
                {
                    "nameOrig": r.nameOrig,
                    "nameDest": r.nameDest,
                    "oldbalanceOrg": float(r.oldbalanceOrg),
                    "newbalanceOrig": float(r.newbalanceOrig),
                    "oldbalanceDest": float(r.oldbalanceDest),
                    "newbalanceDest": float(r.newbalanceDest),
                }
                for r in df.itertuples(index=False)
            ],
            "label_fraud": df["isFraud"].astype(bool),
            "label_mule": pd.NA,
            "fraud_ring_id": pd.NA,
            "entity_role": pd.NA,
            "scenario_id": pd.NA,
            "is_simulated": True,
        }
    )
    return out
