# Local operations and Docker

## Native run

Activate the venv, install optional dependencies once, and generate canonical synthetic data:

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[data,ml,graph,api,dashboard,monitoring,dev]"
uv run --active python scripts/ingest_data.py --dataset synthetic
uv run --active python scripts/build_graph.py --dataset synthetic
uv run --active python scripts/evaluate_synthetic.py
```

Use separate terminals for API and dashboard. The dashboard’s alert review form calls the API, so the API must be running for status changes.
Run `uv run --active alembic upgrade head` once before first starting the API.

## Compose services

`docker compose up --build` starts PostgreSQL, MLflow, FastAPI, Streamlit, Prometheus, and Grafana. Dataset, report, and model directories are bind-mounted from the host; raw/interim data is excluded from the image. All published ports bind to `127.0.0.1`. Images run as a non-root application user. Compose credentials are demo defaults; set strong `POSTGRES_PASSWORD` and `GRAFANA_ADMIN_PASSWORD` values in an ignored `.env` file before sharing a machine.

To enable `/predict`, train and export a model, then set `FRAUD_MODEL_PATH` in `.env` to the bundle under `artifacts/serving/`. An optional `FRAUD_MODEL_THRESHOLD` overrides the validation-selected threshold for local policy experiments. Without a bundle, the API remains available for its hybrid-score route and `/predict` returns 503.

Prometheus is at `http://127.0.0.1:9090`; Grafana is at `http://127.0.0.1:3000` (admin password comes from `GRAFANA_ADMIN_PASSWORD`). A provisioned dashboard displays prediction throughput, p95 request latency, decision rates, and alert counts.

To stop: `docker compose down`. To remove local demo database/tracking data too: `docker compose down -v` (this deletes the Compose-managed local volumes).

## Troubleshooting

- API `/ready` returns 503: check `FRAUD_DATABASE_URL` and PostgreSQL health.
- No graph pages: run `scripts/build_graph.py` after ingestion.
- No alerts: the hybrid score must meet the configured review threshold.
- `/predict` returns 503: export a candidate bundle and set `FRAUD_MODEL_PATH`; check that its adjacent JSON sidecar checksum matches.
- GNN import failure: install the `graph` extra and verify PyTorch/PyG compatibility with Python 3.12.
- Kaggle download failure: authenticate Kaggle and accept the IEEE-CIS competition rules where applicable.
