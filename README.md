# Graph-Mule-Fraud

Graph-based mule account and fraud ring detection platform with hybrid ML + graph risk scoring.

This project detects suspicious accounts and fraud rings from transaction data. It combines a tabular fraud model with graph signals (account connectivity, PageRank, communities) and shows the results in a Next.js investigation dashboard.

> This is an educational and research project. It uses public and synthetic data. It does not connect to a real payment network, block real transactions, or replace bank compliance systems.

## Highlights

- End-to-end pipeline: ingest -> canonical data -> tabular ML -> account graph -> communities -> hybrid risk -> API -> dashboard.
- Hybrid account risk: 65% ML transaction probability + 35% graph risk.
- FastAPI backend for accounts, transactions, graph neighborhoods, fraud rings, alerts, and model info.
- Next.js 14 dashboard with account search, investigation profiles, graph views, and community explorer.
- PaySim dataset support: 294,797 accounts, 200,000 transactions, 94,797 communities.
- Synthetic data pipeline with labeled mule rings for evaluation.
- Tests for graph risk scoring and API behavior.

## Results on PaySim

Account-level evaluation (293 fraud accounts out of 294,797 accounts). The target is a proxy label, not ground-truth mule labels.

| Method | PR-AUC |
|---|---:|
| Pure ML (Random Forest transaction score, max per account) | 0.985 |
| Hybrid: 65% ML + 35% Graph | 0.979 |
| Hybrid: 50% ML + 50% Graph | 0.975 |
| Hybrid: 35% ML + 65% Graph | 0.776 |
| Pure graph heuristic | 0.002 |

The 65/35 split was chosen because it keeps strong ML accuracy while adding graph context. At this split, 217 accounts are HIGH risk and 74 are MEDIUM risk.

## How Risk Scoring Works

Account risk uses the hybrid formula:

```text
account_risk = (1 - graph_weight) * ml_probability + graph_weight * graph_risk
```

With the default `graph_weight = 0.35`:

```text
account_risk = 0.65 * ml_probability + 0.35 * graph_risk
```

Where:

- `ml_probability` is the highest fraud probability among the account's transactions from the Random Forest model.
- `graph_risk` is `max(account heuristic risk, community risk)`.
- Account heuristic risk uses continuous, label-free signals: in/out-degree, saturation fan-in/fan-out, turnover balance, activity, and PageRank, scaled by max evidence.
- Community risk uses graph structure signals and is normalized by the max score in the snapshot.

Risk categories and actions are configured in `configs/application/default.yaml`:

- Review threshold: `0.5`
- Hold threshold: `0.8`
- Categories: `LOW`, `MEDIUM`, `HIGH`
- Decisions: `ALLOW`, `REVIEW`, `SIMULATED_HOLD`

## Architecture

```mermaid
flowchart LR
    RAW[Raw Transaction Data] --> ING[Ingest + Validate]
    ING --> CAN[Canonical Parquet]
    CAN --> ML[Tabular ML Model]
    CAN --> GRAPH[Account Graph]
    GRAPH --> AN[Snapshots + PageRank + Communities]
    ML --> RISK[Hybrid Risk Fusion]
    AN --> RISK
    RISK --> API[FastAPI Backend]
    API --> UI[Next.js Dashboard]
    API --> DB[(SQLite / PostgreSQL)]
```

Graph features use only transactions before the scoring time (`event_time < cutoff`). Synthetic labels are not used as model features.

## Dashboard Features

| Page | What it shows |
|---|---|
| Dashboard (`/`) | Total accounts, communities, transactions, risk summary, model info, system status, quick actions |
| Accounts (`/users`) | Search, sort, paginate accounts with risk category, risk %, degree, and PageRank |
| Account Profile (`/users/[id]`) | Overview, relationships, algorithm results, canonical graph, Neo4j graph tab, transactions, timeline |
| Communities (`/communities`) | Fraud ring cards with risk score, size, reason codes, and pagination |
| Transactions (`/transactions`) | Recent scored transactions with amount and risk category |
| Alerts (`/alerts`) | Alert queue with status and investigate action |
| Models (`/models`) | Model metrics: PR-AUC, ROC-AUC, Best F1, threshold |
| Settings (`/settings`) | API, Neo4j, dataset, and system settings |

The dashboard runs on `http://localhost:3000`. `/api/*` is rewritten to the FastAPI backend at `http://127.0.0.1:8001/*`.

## Tech Stack

- **Backend**: Python 3.12, FastAPI, SQLAlchemy, Alembic
- **ML**: scikit-learn, XGBoost, joblib
- **Graph**: NetworkX, community detection, PageRank
- **Optional GNN**: PyTorch Geometric (GraphSAGE, GAT experiments)
- **Frontend**: Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS, shadcn/ui, React Flow, vis-network
- **Data**: Parquet, SQLite (local dev), PostgreSQL (optional)
- **Tooling**: uv, pytest, ruff, Docker Compose, GitHub Actions, Terraform (configuration only)

## Project Structure

```text
.
├── src/fraud_platform/
│   ├── data/          # Dataset adapters, validation, generators
│   ├── features/      # Leakage-aware feature engineering
│   ├── graph/         # Graphs, snapshots, account features, communities, risk
│   ├── models/        # Tabular models, GNN experiments, model registry
│   ├── risk/          # Hybrid risk fusion and evaluation
│   ├── api/           # FastAPI app and routes
│   ├── database/      # SQLAlchemy schema and engine
│   └── streaming/     # Local replay and Kinesis producer adapter
├── scripts/           # CLI workflows (ingest, train, build graph, evaluate)
├── dashboard-react/   # Next.js investigation dashboard
├── dashboard/         # Streamlit analyst dashboard
├── configs/           # Application configuration
├── tests/             # Unit and integration tests
├── docs/              # Architecture, datasets, deployment, operations docs
├── data/              # Local data (not committed)
└── artifacts/         # Models and generated artifacts (not committed)
```

## Getting Started

### Prerequisites

- Python 3.12 and [uv](https://docs.astral.sh/uv/)
- Node.js 18+ and npm (for the React dashboard)
- Git Bash, PowerShell, or a terminal of your choice

### 1. Clone and install backend

```bash
git clone https://github.com/Ritansh-7/graph-mule-fraud.git
cd graph-mule-fraud

uv venv --python 3.12 .venv
uv pip install --python .venv/Scripts/python.exe -e ".[data,ml,graph,api,dashboard,monitoring,dev]"
```

On macOS/Linux, replace `.venv/Scripts/python.exe` with `.venv/bin/python`.

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` as needed. Never commit `.env`.

### 3. Build data and graph snapshots

```bash
uv run --active python scripts/ingest_data.py --dataset synthetic
uv run --active python scripts/build_graph.py --dataset synthetic

uv run --active python scripts/build_graph.py --dataset paysim
```

### 4. Start the API

```bash
uv run --active alembic upgrade head
uv run --active uvicorn fraud_platform.api.main:app --host 127.0.0.1 --port 8001
```

API docs: `http://127.0.0.1:8001/docs`

### 5. Start the React dashboard

```bash
cd dashboard-react
npm install
npm run dev
```

Open `http://localhost:3000`.

### 6. Optional: train a model bundle

```bash
uv run --active python scripts/export_model_bundle.py --dataset ulb --model xgboost --version ulb-xgboost-v1
```

Then set `FRAUD_MODEL_PATH` in `.env` to the exported artifact and restart the API.

## Main API Endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Service health |
| `GET /accounts?limit=&offset=&search=&dataset=` | Paginated accounts with risk scores |
| `GET /accounts/{account_id}` | Account profile, risk breakdown, related accounts, algorithm results |
| `GET /graph/{account_id}?dataset=&hops=` | Account graph neighborhood (nodes and edges) |
| `GET /fraud-rings?dataset=&limit=&offset=` | Paginated communities with risk and reason codes |
| `GET /transactions?limit=` | Recent transactions |
| `GET /alerts` | Alert queue |
| `GET /models`, `GET /model-info` | Model registry and loaded model info |

## Tests

```bash
uv run --active pytest tests/unit/test_graph_risk.py tests/unit/test_api.py
```

Full suite and lint:

```bash
uv run --active pytest
uv run --active ruff check .
```

Type check frontend:

```bash
cd dashboard-react
npx tsc --noEmit
```

## Configuration

Default settings live in `configs/application/default.yaml`. Environment variables in `.env` override them.

Important variables:

| Variable | Default | Purpose |
|---|---|---|
| `FRAUD_DATABASE_URL` | `sqlite:///./fraud_dev.db` | Database connection |
| `FRAUD_MODEL_PATH` | unset | Path to a serving model artifact |
| `FRAUD_MODEL_THRESHOLD` | unset | Override validation-selected threshold |
| `FRAUD_RISK_GRAPH_WEIGHT` | `0.35` | Weight of graph risk in hybrid score |
| `FRAUD_RISK_REVIEW_THRESHOLD` | `0.5` | Review threshold |
| `FRAUD_RISK_HOLD_THRESHOLD` | `0.8` | Simulated hold threshold |
| `NEO4J_URI` | unset | Optional Neo4j connection |

## Notes and Limitations

- PaySim account labels are proxy labels; results show separation on that proxy, not verified real-world fraud.
- Synthetic graph evaluation uses small cohorts and is for pipeline validation, not performance claims.
- The Neo4j tab in the dashboard uses the local API graph data; live Neo4j is optional and needs separate setup.
- Some dashboard elements (timeline, settings form, export/block buttons, alert search/filter) are display-only placeholders.
- `SIMULATED_HOLD` is a demo decision only. No real transactions are blocked.
- Large data files, model artifacts, and secrets are excluded from Git by `.gitignore`.

## License

Add a license file if you plan to share this publicly. Educational and research use only.
