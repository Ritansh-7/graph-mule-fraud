"""Pandera schemas for raw datasets and the canonical transaction schema."""

from __future__ import annotations

from pandera.pandas import Check, Column, DataFrameSchema

PAYSIM_RAW_SCHEMA = DataFrameSchema(
    {
        "step": Column(int, checks=Check.ge(0), nullable=False),
        "type": Column(
            str,
            checks=Check.isin(["CASH_IN", "CASH_OUT", "DEBIT", "PAYMENT", "TRANSFER"]),
            nullable=False,
        ),
        "amount": Column(float, checks=Check.ge(0), nullable=False),
        "nameOrig": Column(str, nullable=False),
        "oldbalanceOrg": Column(float, checks=Check.ge(0), nullable=False),
        "newbalanceOrig": Column(float, checks=Check.ge(0), nullable=False),
        "nameDest": Column(str, nullable=False),
        "oldbalanceDest": Column(float, checks=Check.ge(0), nullable=False),
        "newbalanceDest": Column(float, checks=Check.ge(0), nullable=False),
        "isFraud": Column(int, checks=Check.isin([0, 1]), nullable=False),
        "isFlaggedFraud": Column(int, checks=Check.isin([0, 1]), nullable=False),
    },
    strict=False,
    coerce=True,
)

ULB_RAW_SCHEMA = DataFrameSchema(
    {
        "Time": Column(float, checks=Check.ge(0), nullable=False),
        **{f"V{i}": Column(float, nullable=True) for i in range(1, 29)},
        "Amount": Column(float, checks=Check.ge(0), nullable=False),
        "Class": Column(int, checks=Check.isin([0, 1]), nullable=False),
    },
    strict=False,
    coerce=True,
)

CANONICAL_SCHEMA = DataFrameSchema(
    {
        "transaction_id": Column(str, nullable=False, unique=True),
        "source_dataset": Column(str, nullable=False),
        "event_time": Column(float, checks=Check.ge(0), nullable=False),
        "amount": Column(float, checks=Check.ge(0), nullable=False),
        "currency": Column(str, nullable=False),
        "tx_type": Column(str, nullable=False),
        "source_account": Column(str, nullable=True),
        "dest_account": Column(str, nullable=True),
        "attributes": Column(object, nullable=True),  # dict per row
        "label_fraud": Column("boolean", nullable=True),
        "label_mule": Column("boolean", nullable=True),
        "fraud_ring_id": Column(str, nullable=True),
        "entity_role": Column(str, nullable=True),
        "scenario_id": Column(str, nullable=True),
        "is_simulated": Column("boolean", nullable=False),
    },
    strict=False,
    coerce=True,
)


def schema_for(dataset: str) -> DataFrameSchema:
    """Return the raw schema for a known dataset name."""
    return {
        "paysim": PAYSIM_RAW_SCHEMA,
        "ulb": ULB_RAW_SCHEMA,
    }[dataset]
