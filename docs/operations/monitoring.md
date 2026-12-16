# Local monitoring and delayed-label simulation

`docker compose up --build` includes API Prometheus metrics, Prometheus scraping, and provisioned Grafana. Open Prometheus at `http://127.0.0.1:9090` and Grafana at `http://127.0.0.1:3000`. The supplied dashboard shows prediction throughput, request latency, score decisions, and created alert totals. Prometheus evaluates local rules for an unreachable API, a sustained invalid-input rate above 5%, and successful prediction p95 latency above one second. Check **Alerts** in Prometheus to see firing states. No Alertmanager receiver is configured, so these rules do not send notifications. Metrics are process-local counters/histograms and reset on API restart; they are demonstration telemetry, not durable production monitoring.

## Gmail alert email

The API sends an email in a background task when a new transaction creates a REVIEW or SIMULATED_HOLD alert. Idempotent replays do not resend. The sender uses the Gmail API with the narrow `gmail.send` OAuth scope; client secrets and refresh tokens are kept in the Git-ignored `.env` file.

1. Enable the Gmail API for the Google Cloud project and configure the OAuth consent screen/client. For a Web application OAuth client, add `http://localhost:8765/` as an authorized redirect URI.
2. Install the optional setup dependency: `uv pip install --python .venv\Scripts\python.exe -e ".[email]"`.
3. Run `uv run --active python scripts/configure_gmail_alerts.py`. Enter the client ID and secret in the local prompts, sign in to the sending Gmail account, and grant the send permission. The script saves the OAuth refresh token and email settings to `.env` without printing the secret values.
4. Restart the API. Check `/notifications/status` or the Alerts tab in Streamlit; it reports whether the required settings are present and the recipient.

The user consent step is required to obtain a refresh token; a client ID and client secret alone cannot send Gmail messages. Do not paste OAuth secrets or refresh tokens into chat or commit them.

For data drift, compare a training/reference feature Parquet with a later sample:

```powershell
uv run --active python scripts/monitor_drift.py --reference <reference.parquet> --current <current.parquet> --columns amount V1 V14
```

The script writes PSI values and LOW/MODERATE/HIGH bands. PSI indicates distribution change; it does not prove accuracy has fallen. The ULB dataset is static, so any later sample or delayed label report is a held-out simulation, not live banking telemetry. Compare predictions to labels only after the simulated label-delay boundary, and never use those labels to retune on the test period.

Run the explicit delayed-label simulation with:

```powershell
uv run --active python scripts/simulate_delayed_labels.py --model xgboost --delay-seconds 3600
```

It reveals labels only after the configured elapsed-time delay within the untouched holdout and writes `reports/monitoring/ulb_delayed_label_simulation.json`.

Local failure list in the asynchronous processor acts as an in-memory dead-letter record. It is lost on process restart; durable queue depth, CPU/memory exporters, paging, and production alert routing are not configured here.
