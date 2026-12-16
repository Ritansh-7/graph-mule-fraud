"""ULB Credit Card Fraud adapter → canonical transactions (tabular benchmark).

ULB has no account identifiers: source_account/dest_account stay null and no
graph is ever built from it. `Time` is seconds-since-first-transaction.
"""

from __future__ import annotations

import pandas as pd

V_COLS = [f"V{i}" for i in range(1, 29)]


def adapt_ulb(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["_row"] = range(len(df))
    attrs = df[V_COLS + ["Amount"]].to_dict("records")
    return pd.DataFrame(
        {
            "transaction_id": "ulb:" + df.index.astype(str),
            "source_dataset": "ulb",
            "event_time": df["Time"].astype(float),
            "amount": df["Amount"].astype(float),
            "currency": "USD",
            "tx_type": "CARD",
            "source_account": pd.NA,
            "dest_account": pd.NA,
            "attributes": [
                {**a, "Time": float(r.Time)}
                for a, r in zip(attrs, df.itertuples(index=False), strict=True)
            ],
            "label_fraud": df["Class"].astype(bool),
            "label_mule": pd.NA,
            "fraud_ring_id": pd.NA,
            "entity_role": pd.NA,
            "scenario_id": pd.NA,
            "is_simulated": False,
        }
    )
