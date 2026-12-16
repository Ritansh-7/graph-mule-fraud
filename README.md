# Graph-Based Fraud Ring and Mule Account Detection

An educational, local-first transaction intelligence platform combining tabular fraud models, account graphs, community signals, GNN experiments, hybrid risk decisions, analyst alerts, and simulated streaming.

This is a research and portfolio system using public and synthetic data. It does not connect to a payment network, block real transactions, or claim bank certification. A `SIMULATED_HOLD` is only a demo decision.

## What is implemented

- Canonical ingestion and quality reports for PaySim, IEEE-CIS, ULB, and deterministic synthetic data.
- Tabular Logistic Regression, Random Forest, and XGBoost training with chronological splits, validation threshold selection, untouched test evaluation, local model artifacts, and optional MLflow tracking.
- PaySim/synthetic directed transaction multigraphs, IEEE-CIS transaction-attribute graph, strict pre-cutoff snapshots, account activity, centrality, Louvain communities, multi-hop features, mule candidate scores, and synthetic ring-recovery metrics.
- PyTorch Geometric GraphSAGE and GAT experiments compared with graph-feature XGBoost. PaySim targets are explicitly proxy labels; synthetic mule labels are used only as targets/evaluation.
- Hybrid risk fusion with risk categories, decisions, reason codes, and optional isotonic calibration fitted on held-out validation data.
- FastAPI scoring, transaction/account lookups, fraud-ring and alert endpoints, SQLite/PostgreSQL persistence, idempotency, alert lifecycle, and analyst review history.
- Streamlit analyst dashboard, async local event replay with retries/deduplication, Kinesis producer adapter, PSI drift helper, Docker Compose, CI, and Terraform building blocks.

## Architecture

```mermaid
flowchart LR
  CSV[Public or synthetic CSV] --> ING[Adapters + validation]
  ING --> CAN[Canonical Parquet]
  CAN --> TAB[Temporal tabular features + classifiers]
  CAN --> GRAPH[Account / heterogeneous graph]
  GRAPH --> ANALYTICS[Snapshots, graph features, communities]
  GRAPH --> GNN[GraphSAGE / GAT experiments]
  TAB --> HYBRID[Hybrid risk policy]
  ANALYTICS --> HYBRID
  GNN --> HYBRID
  HYBRID --> API[FastAPI]
  API --> DB[(SQLite / PostgreSQL)]
  DB --> ALERT[Alert review]
  API --> DASH[Streamlit dashboard]
  CAN --> STREAM[Async replay]
  STREAM --> HYBRID
```

Graph features for a score at time `T` use only transactions with `event_time < T`. Rows sharing a timestamp are scored from the same prior snapshot. Synthetic labels are never included in model feature allowlists.

## Setup

Requires Python 3.12 and `uv`.

```powershell
cd D:\MuleFraud
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[data,ml,graph,api,dashboard,monitoring,dev]"
```

Kaggle datasets require an API token. IEEE-CIS additionally requires accepting competition rules. Do not commit credentials or real customer data.

## Local workflow

Generate canonical synthetic transactions and account labels:

```powershell
uv run --active python scripts/ingest_data.py --dataset synthetic
```

Build snapshot features, communities, and risk candidates:

```powershell
uv run --active python scripts/build_graph.py --dataset synthetic
uv run --active python scripts/evaluate_synthetic.py
uv run --active python scripts/build_graph.py --dataset paysim
uv run --active python scripts/build_graph.py --dataset paysim --transaction-centric
uv run --active python scripts/evaluate_paysim_accounts.py
```

Generate EDA and train models on the locally supplied ULB credit-card benchmark:

```powershell
uv run --active python scripts/ingest_data.py --dataset ulb
uv run --active python scripts/eda_ulb.py
uv run --active python scripts/train_model.py --dataset ulb
uv run --active python scripts/train_decision_tree.py --dataset ulb
uv run --active python scripts/compare_imbalance.py
uv run --active python scripts/analyze_errors.py --dataset ulb --model xgboost
```

The EDA writes a data dictionary, quality findings, and plots under `reports/eda/ulb/`. The CSV contains 284,807 records, 492 frauds, no missing cells, and 1,081 exact duplicates. The raw source remains unchanged and excluded from Git. Current measured results and limitations are in [modeling notes](docs/models/modeling.md).

To export a chosen version as the API's local serving bundle, then set `FRAUD_MODEL_PATH` in `.env` to that artifact and restart the API:

```powershell
uv run --active python scripts/export_model_bundle.py --dataset ulb --model xgboost --version ulb-xgboost-v1
```

The exporter refuses to overwrite a version. The API verifies the bundle checksum at startup, applies the dataset-specific ULB or IEEE-CIS feature transform, and uses the validation-selected threshold unless `FRAUD_MODEL_THRESHOLD` overrides it.

Train the optional graph-learning comparison:

```powershell
uv run --active python scripts/train_gnn.py --dataset synthetic
```

## Neo4j Integration (Optional)

For advanced graph visualization and Bloom-style investigations, you can export canonical graphs to Neo4j:

1. Install and start Neo4j locally (Neo4j Desktop recommended)
2. Install APOC plugin (required for batch imports)
3. Configure Neo4j settings in `.env` (see `.env.example`)
4. Export graph data:

```powershell
uv run --active python scripts/export_to_neo4j.py --dataset synthetic --clear
uv run --active python scripts/export_to_neo4j.py --dataset paysim
```

5. Access Neo4j Browser at http://localhost:7474
6. Run the enhanced KYC-style dashboard:

```powershell
uv run --active streamlit run dashboard/app_enhanced.py
```

See [Neo4j Integration Guide](docs/neo4j_integration.md) for detailed setup instructions.

The IEEE-CIS training files are present under data/raw/ieee_cis/. Run the dataset-specific pipeline:

- uv run --active python scripts/ingest_data.py --dataset ieee-cis
- uv run --active python scripts/eda_ieee_cis.py
- uv run --active python scripts/train_ieee_baseline.py --max-rows 20000 --estimators 80
- uv run --active python scripts/train_ieee_hetero_gnn.py --max-rows 20000 --epochs 20

The EDA and data dictionary are in reports/eda/ieee-cis/ and docs/datasets/ieee_cis_data_dictionary.md. The comparison is an exploratory deterministic sample; GraphSAGE did not outperform the tabular baseline in that run. Validation/test graph nodes link only to categorical values observed in the training-period graph. Export the current XGBoost candidate with uv run --active python scripts/export_model_bundle.py --dataset ieee-cis --model xgboost --version ieee-cis-20k-s42-r2.

Start the API and dashboard in separate terminals:

```powershell
uv run --active alembic upgrade head
uv run --active uvicorn fraud_platform.api.main:app --reload --port 8000
uv run --active streamlit run dashboard/app.py
```

**Modern React Dashboard (Recommended):**

For a high-performance, production-ready dashboard with modern UI:

```powershell
cd dashboard-react
npm install
npm run dev
```

The React dashboard includes:
- Virtual scrolling for large datasets (10,000+ accounts)
- Complete user profiles with all algorithm results
- Interactive canonical graph (React Flow)
- Neo4j graph integration (vis-network)
- Modern dark theme with shadcn/ui
- No lag - optimized for performance

See [dashboard-react/README.md](dashboard-react/README.md) for details.

The API docs are at `http://127.0.0.1:8000/docs`. Configure `FRAUD_MODEL_PATH` to an exported checksum-verified bundle to enable `/predict` and `/predict/batch`; without one, those endpoints return 503 while the upstream hybrid `/transactions/score` route remains available. The service returns model version, threshold, request ID, class and risk outputs, and records model/audit metadata.

Replay a small event sample:

```powershell
uv run --active python scripts/replay_stream.py --dataset synthetic --limit 500
```

## Docker

Docker Compose starts PostgreSQL, MLflow, the API, dashboard, Prometheus, and Grafana. It mounts local data and binds published ports to loopback only.

```powershell
docker compose up --build
```

Open `http://127.0.0.1:8501`, `http://127.0.0.1:8000/docs`, `http://127.0.0.1:9090`, and `http://127.0.0.1:3000`. Set non-default database and Grafana passwords in a local `.env`. Docker is not installed in this authoring environment, so Compose and image build are configured but unexecuted.

## Verification

```powershell
uv run --active pytest
uv run --active ruff check .
uv run --active ruff format --check .
```

Some graph experiments use small synthetic cohorts and are for pipeline verification, not performance claims. Reports include the evaluated sample sizes and label provenance.

## Cloud boundary

Terraform and the Kinesis producer are configuration/adapters only. No AWS resources are created automatically. A real apply needs AWS credentials, a reviewed cost estimate, private-network/security settings, and explicit deployment approval. See [AWS notes](docs/deployment/aws.md).

## Project map

| Path | Purpose |
|---|---|
| `src/fraud_platform/data/` | Adapters, validation, manifests, generators |
| `src/fraud_platform/features/` | Leakage-aware transaction feature engineering |
| `src/fraud_platform/graph/` | Graphs, snapshots, account features, communities |
| `src/fraud_platform/models/` | Tabular training, PyG GNNs, MLflow, local registry |
| `src/fraud_platform/risk/` | Account scoring, fusion, evaluation |
| `src/fraud_platform/api/` | FastAPI request and service layer |
| `src/fraud_platform/database/` | SQLAlchemy schema and engine |
| `src/fraud_platform/streaming/` | Local async replay and Kinesis producer |
| `dashboard/` | Analyst investigation app |
| `scripts/` | Repeatable CLI workflows |
| `docs/` | Architecture, API, deployment, and operations guides |

See [milestone status](docs/operations/milestone_checklist.md), [system design](docs/architecture/system_design.md), and [data strategy](docs/datasets/dataset_strategy.md).
