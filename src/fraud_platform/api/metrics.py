"""Optional Prometheus counters; the API still runs without monitoring extras."""

try:
    from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

    SCORE_REQUESTS = Counter("fraud_score_requests_total", "Scoring requests", ["decision"])
    ALERTS_CREATED = Counter("fraud_alerts_created_total", "Alerts created")
    PREDICTION_LATENCY = Histogram(
        "fraud_prediction_latency_seconds", "Prediction request latency", ["method", "status"]
    )
    PREDICTION_REQUESTS = Counter(
        "fraud_prediction_requests_total", "Model inference requests", ["outcome"]
    )
    AVAILABLE = True
except ImportError:  # pragma: no cover - exercised in API-only installs
    CONTENT_TYPE_LATEST = "text/plain"
    AVAILABLE = False
    SCORE_REQUESTS = None
    ALERTS_CREATED = None
    PREDICTION_LATENCY = None
    PREDICTION_REQUESTS = None

    def generate_latest():
        return b""
