"""Hybrid risk fusion and deterministic decision policy."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from sklearn.isotonic import IsotonicRegression


@dataclass(frozen=True)
class RiskAssessment:
    risk_score: float
    risk_category: str
    decision: str
    reason_codes: list[str]
    model_version: str

    def to_dict(self) -> dict:
        return asdict(self)


class HybridRiskEngine:
    """Weighted probabilistic fusion with configurable review/hold thresholds."""

    def __init__(
        self,
        review_threshold: float = 0.5,
        hold_threshold: float = 0.8,
        graph_weight: float = 0.35,
        model_version: str = "development",
    ) -> None:
        if not 0 <= review_threshold < hold_threshold <= 1:
            raise ValueError("thresholds must satisfy 0 <= review < hold <= 1")
        if not 0 <= graph_weight <= 1:
            raise ValueError("graph_weight must be in [0, 1]")
        self.review_threshold = review_threshold
        self.hold_threshold = hold_threshold
        self.graph_weight = graph_weight
        self.model_version = model_version
        self.calibrator: IsotonicRegression | None = None

    def fit_calibrator(self, validation_scores: list[float], validation_labels: list[int]) -> None:
        """Fit an isotonic calibration map on held-out validation scores only."""
        if len(validation_scores) != len(validation_labels) or len(validation_scores) < 20:
            raise ValueError("calibration requires at least 20 paired validation examples")
        if len(set(validation_labels)) < 2:
            raise ValueError("calibration labels must contain both classes")
        self.calibrator = IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip")
        self.calibrator.fit(validation_scores, validation_labels)

    def set_calibrator(self, calibrator: IsotonicRegression) -> None:
        """Attach a previously fitted calibrator loaded from a trusted artifact."""
        self.calibrator = calibrator

    def score(
        self,
        transaction_probability: float,
        *,
        source_account_risk: float = 0.0,
        destination_account_risk: float = 0.0,
        community_risk: float = 0.0,
        simulated: bool = True,
        reason_codes: list[str] | None = None,
    ) -> RiskAssessment:
        values = [
            transaction_probability,
            source_account_risk,
            destination_account_risk,
            community_risk,
        ]
        if any(not 0 <= float(v) <= 1 for v in values):
            raise ValueError("all risk inputs must be probabilities in [0, 1]")
        graph_risk = max(source_account_risk, destination_account_risk, community_risk)
        risk = (1 - self.graph_weight) * transaction_probability + self.graph_weight * graph_risk
        if self.calibrator is not None:
            risk = float(self.calibrator.predict([risk])[0])
        reasons = list(dict.fromkeys(reason_codes or []))
        if transaction_probability >= self.review_threshold:
            reasons.append("ELEVATED_TRANSACTION_MODEL_SCORE")
        if source_account_risk >= self.review_threshold:
            reasons.append("ELEVATED_SOURCE_ACCOUNT_RISK")
        if destination_account_risk >= self.review_threshold:
            reasons.append("ELEVATED_DESTINATION_ACCOUNT_RISK")
        if community_risk >= self.review_threshold:
            reasons.append("ELEVATED_COMMUNITY_RISK")
        if risk >= self.hold_threshold and simulated:
            decision, category = "SIMULATED_HOLD", "HIGH"
        elif risk >= self.review_threshold:
            decision, category = "REVIEW", "MEDIUM" if risk < self.hold_threshold else "HIGH"
        else:
            decision, category = "ALLOW", "LOW"
        return RiskAssessment(
            round(float(risk), 6),
            category,
            decision,
            list(dict.fromkeys(reasons)),
            self.model_version,
        )
