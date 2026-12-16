# API guide

The API supports two paths: `/predict` and `/predict/batch` load one checksum-verified local model bundle at startup; `/transactions/score` accepts an upstream probability for graph/hybrid callers. Both paths persist scores and create alerts when policy thresholds are crossed.

## Run it

```powershell
uv run --active alembic upgrade head
uv run --active uvicorn fraud_platform.api.main:app --reload --port 8000
```

The default database is SQLite at `fraud_dev.db`; set `FRAUD_DATABASE_URL` to a SQLAlchemy PostgreSQL URL for PostgreSQL. Apply Alembic migrations before starting the API. Set `FRAUD_MODEL_PATH` to an exported bundle to enable model inference; the sidecar checksum is checked once during startup. `FRAUD_MODEL_THRESHOLD` optionally overrides the validation-selected threshold. OpenAPI UI is available at `/docs`.

For the ULB card model, `/predict` expects the top-level transaction ID, time, amount, plus a `features` object containing `Time`, `Amount`, and every `V1` through `V28`. The service derives `event_time`, `amount`, and `log_amount` using the same feature contract used in training. Feature keys must match exactly. Batch requests contain 1–200 transactions and are fully validated before any persistence.

For an exported IEEE-CIS model, /predict takes event_time, amount, tx_type (the source ProductCD), and optional categorical values in features such as card1, card4, P_emaildomain, DeviceType, and DeviceInfo. Omitted attributes are treated as missing; unknown field names are rejected. Example request:

    {
      "transaction_id": "ieee-demo-1",
      "event_time": 10300000,
      "amount": 81.5,
      "tx_type": "W",
      "features": {"card1": "12345", "card4": "visa", "P_emaildomain": "gmail.com"}
    }

Do not send isFraud or TransactionID as model features. The IEEE-CIS model was evaluated on a deterministic sample and remains an unpromoted local candidate.

## Score a transaction

```powershell
$body = @{
  transaction_id = "demo-tx-001"
  event_time = 100
  amount = 1250.00
  source_account = "acct:demo-source"
  dest_account = "acct:demo-destination"
  tx_type = "TRANSFER"
  transaction_probability = 0.72
  source_account_risk = 0.15
  destination_account_risk = 0.68
  community_risk = 0.55
  simulated = $true
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/transactions/score `
  -Headers @{"Idempotency-Key" = "demo-event-001"} `
  -ContentType "application/json" -Body $body
```

Example response (illustrative):

```json
{
  "transaction_id": "demo-tx-001",
  "risk_score": 0.705,
  "risk_category": "MEDIUM",
  "decision": "REVIEW",
  "reason_codes": ["ELEVATED_TRANSACTION_MODEL_SCORE", "ELEVATED_DESTINATION_ACCOUNT_RISK", "ELEVATED_COMMUNITY_RISK"],
  "model_version": "development",
  "idempotent_replay": false
}
```

## Routes

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/ready` | Liveness and database readiness |
| GET | `/models/version` | Active scorer/version label |
| GET | `/model-info` | Loaded model, version, threshold, and artifact checksum |
| GET | `/notifications/status` | Gmail alert configuration status and recipient (never returns secrets) |
| POST | `/predict` | Model inference, threshold decision, score/alert persistence, prediction audit |
| POST | `/predict/batch` | Batch model inference (up to 200 rows) |
| GET | `/metrics` | Prometheus counters and latency histogram |
| POST | `/transactions/score` | Idempotent hybrid scoring and persistence |
| GET | `/transactions` | Recent scored transactions |
| GET | `/accounts`, `/accounts/{account_id}` | Accounts ranked by stored score and account history |
| GET | `/fraud-rings?dataset=synthetic` | Latest stored community risk report |
| GET | `/alerts` | Alerts, optionally filtered by status |
| POST | `/alerts/{id}/review` | Analyst status transition and audit note |
| GET | `/alerts/{id}/history` | Review history |

## Decisions and limitations

`/predict` returns model fraud probability, thresholded class, hybrid risk level, model version, request ID, prediction timestamp, and latency. Model versions and prediction audit metadata are persisted without raw feature vectors. The hybrid score is a weighted combination of transaction probability and the highest account/community risk. The default graph weight is 0.35. Review and simulated-hold thresholds come from `FRAUD_RISK_REVIEW_THRESHOLD` and `FRAUD_RISK_HOLD_THRESHOLD`.

No authentication or authorization is configured; bind to loopback for local use. Production use requires identity, access controls, secrets management, request limits, migrations, and operational review.
