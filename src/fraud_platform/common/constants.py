"""Shared constants and enumerations for the fraud platform."""

from enum import StrEnum


class SourceDataset(StrEnum):
    PAYSIM = "paysim"
    IEEE_CIS = "ieee_cis"
    ULB = "ulb"
    SYNTHETIC = "synthetic"


class NodeType(StrEnum):
    ACCOUNT = "account"
    MERCHANT = "merchant"
    TRANSACTION = "transaction"
    CARD_ATTR = "card_attr"
    DEVICE_ATTR = "device_attr"
    ADDR_ATTR = "addr_attr"
    EMAIL_ATTR = "email_attr"


class EdgeType(StrEnum):
    TRANSFER = "TRANSFER"
    INITIATED = "INITIATED"
    RECEIVED_BY = "RECEIVED_BY"
    HAS_CARD = "HAS_CARD"
    HAS_DEVICE = "HAS_DEVICE"
    HAS_ADDR = "HAS_ADDR"
    HAS_EMAIL = "HAS_EMAIL"


class RiskCategory(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class Decision(StrEnum):
    ALLOW = "ALLOW"
    REVIEW = "REVIEW"
    SIMULATED_HOLD = "SIMULATED_HOLD"


class AlertStatus(StrEnum):
    NEW = "NEW"
    IN_REVIEW = "IN_REVIEW"
    CONFIRMED = "CONFIRMED"
    CLEARED = "CLEARED"
    ESCALATED = "ESCALATED"


# Canonical transaction schema column order (ground-truth cols excluded from features)
TRANSACTION_COLUMNS = [
    "transaction_id",
    "source_dataset",
    "event_time",
    "amount",
    "currency",
    "tx_type",
    "source_account",
    "dest_account",
    "attributes",
    "label_fraud",
    "label_mule",
    "fraud_ring_id",
    "entity_role",
    "scenario_id",
    "is_simulated",
]

# Columns that must never appear in feature matrices
LABEL_COLUMNS = {
    "label_fraud",
    "label_mule",
    "fraud_ring_id",
    "entity_role",
    "scenario_id",
    "isFraud",
    "isFlaggedFraud",
    "Class",
    "is_fraud_transaction",
}
