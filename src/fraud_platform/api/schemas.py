"""Validated API request and response models."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ScoreRequest(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=200)
    event_time: float = Field(allow_inf_nan=False)
    amount: float = Field(ge=0, allow_inf_nan=False)
    source_account: str | None = Field(default=None, max_length=200)
    dest_account: str | None = Field(default=None, max_length=200)
    tx_type: str = Field(default="TRANSFER", max_length=64)
    transaction_probability: float = Field(
        ge=0, le=1, allow_inf_nan=False, description="Upstream model probability"
    )
    source_account_risk: float = Field(default=0, ge=0, le=1, allow_inf_nan=False)
    destination_account_risk: float = Field(default=0, ge=0, le=1, allow_inf_nan=False)
    community_risk: float = Field(default=0, ge=0, le=1, allow_inf_nan=False)
    reason_codes: list[str] = Field(default_factory=list)
    simulated: bool = True


class ScoreResponse(BaseModel):
    transaction_id: str
    risk_score: float
    risk_category: str
    decision: str
    reason_codes: list[str]
    model_version: str
    idempotent_replay: bool = False


class PredictionRequest(BaseModel):
    transaction_id: str = Field(min_length=1, max_length=200)
    event_time: float = Field(allow_inf_nan=False)
    amount: float = Field(ge=0, allow_inf_nan=False)
    features: dict[str, float | str]
    source_account: str | None = Field(default=None, max_length=200)
    dest_account: str | None = Field(default=None, max_length=200)
    tx_type: str = Field(default="CARD", max_length=64)
    simulated: bool = True


class PredictionResponse(BaseModel):
    transaction_id: str
    fraud_probability: float
    prediction: Literal["legitimate", "fraud"]
    risk_level: Literal["LOW", "MEDIUM", "HIGH"]
    model_version: str
    threshold: float
    prediction_timestamp: datetime
    decision: str
    request_id: str
    latency_ms: float
    idempotent_replay: bool = False


class PredictionBatchRequest(BaseModel):
    transactions: list[PredictionRequest] = Field(min_length=1, max_length=200)


class PredictionBatchResponse(BaseModel):
    results: list[PredictionResponse]


class AlertStatusRequest(BaseModel):
    status: Literal["IN_REVIEW", "CONFIRMED", "CLEARED", "ESCALATED"]
    analyst: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=4000)


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    transaction_id: str
    status: str
    created_at: datetime
    updated_at: datetime
