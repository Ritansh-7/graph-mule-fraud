"""IEEE-CIS adapter → canonical transactions.

The identity file is joined on TransactionID (left join). Identity/card/
device/address/email fields are preserved inside `attributes` with field-name
prefixes so the heterogeneous-graph builder can namespace them. No account
identifiers are invented — source/dest accounts stay null.
"""

from __future__ import annotations

import pandas as pd

ID_PREFIX_COLS = [
    "id_01",
    "id_02",
    "id_03",
    "id_04",
    "id_05",
    "id_06",
    "id_07",
    "id_08",
    "id_09",
    "id_10",
    "id_11",
    "id_12",
    "id_13",
    "id_14",
    "id_15",
    "id_16",
    "id_17",
    "id_18",
    "id_19",
    "id_20",
    "id_21",
    "id_22",
    "id_23",
    "id_24",
    "id_25",
    "id_26",
    "id_27",
    "id_28",
    "id_29",
    "id_30",
    "id_31",
    "id_32",
    "id_33",
    "id_34",
    "id_35",
    "id_36",
    "id_37",
    "id_38",
]

CARD_COLS = ["card1", "card2", "card3", "card4", "card5", "card6"]
DEVICE_COLS = ["DeviceType", "DeviceInfo"]
ADDR_COLS = ["addr1", "addr2", "P_emaildomain", "R_emaildomain"]
MISC_COLS = ["id_30", "id_31", "id_33"]


def adapt_ieee_cis(
    tx: pd.DataFrame,
    identity: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Join transaction + identity frames and emit canonical rows."""
    df = tx.copy()
    if identity is not None and not identity.empty:
        id_cols = [c for c in identity.columns if c != "TransactionID"]
        df = df.merge(identity[["TransactionID"] + id_cols], on="TransactionID", how="left")

    # preserve every remaining column as a namespaced attribute
    attr_cols = [
        c
        for c in df.columns
        if c
        not in {
            "TransactionID",
            "TransactionDT",
            "TransactionAmt",
            "ProductCD",
            "isFraud",
        }
    ]

    attrs = []
    for row in df[attr_cols].itertuples(index=False, name=None):
        d = {}
        for c, v in zip(attr_cols, row, strict=True):
            if pd.isna(v):
                continue
            d[c] = v.item() if hasattr(v, "item") else v
        attrs.append(d)

    is_fraud = df["isFraud"] if "isFraud" in df.columns else pd.Series(pd.NA, index=df.index)
    return pd.DataFrame(
        {
            "transaction_id": "ieee_cis:" + df["TransactionID"].astype(str),
            "source_dataset": "ieee_cis",
            "event_time": df["TransactionDT"].astype(float),
            "amount": df["TransactionAmt"].astype(float),
            "currency": "USD",
            "tx_type": df["ProductCD"].astype(str) if "ProductCD" in df.columns else "CARD",
            "source_account": pd.NA,
            "dest_account": pd.NA,
            "attributes": attrs,
            "label_fraud": is_fraud.astype("boolean"),
            "label_mule": pd.NA,
            "fraud_ring_id": pd.NA,
            "entity_role": pd.NA,
            "scenario_id": pd.NA,
            "is_simulated": False,
        }
    )
