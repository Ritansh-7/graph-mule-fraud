# Local runbook

## Start the native stack

1. Ingest data and train/export a model as described in [retraining](retraining.md).
2. Put database/model paths in the ignored `.env` file.
3. Run `uv run --active alembic upgrade head`.
4. Start API: `uv run --active uvicorn fraud_platform.api.main:app --host 127.0.0.1 --port 8000`.
5. Start dashboard in another terminal: `uv run --active streamlit run dashboard/app.py`.

## Health and troubleshooting

- `GET /health`: process responds.
- `GET /ready`: database is reachable.
- `GET /model-info`: confirms whether an artifact loaded and reports version, threshold, and checksum.
- `/predict` returns 503: configure `FRAUD_MODEL_PATH`; verify matching `.json` sidecar and SHA-256.
- `/predict` returns 422: compare submitted feature keys with model metadata; ULB requests use `Time`, `V1`-`V28`, and `Amount`.
- `/ready` returns 503: check `FRAUD_DATABASE_URL`, migration head, and database availability.
- No alert: inspect the returned decision and configured review/hold thresholds.
- No Prometheus metrics: install the monitoring extra and check `/metrics`.

## Recovery

Restore the previous model by reverting `FRAUD_MODEL_PATH` to its immutable artifact, then restart the API and verify model-info plus a known sample. Back up `fraud_dev.db`, MLflow storage, artifacts, and reports before manual cleanup. Never delete `data/raw` when cleaning generated files; it contains the preserved source CSV.

This portfolio system is a research/demo, not certified for financial deployment, regulatory compliance, or live payment authorization.
