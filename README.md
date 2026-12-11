# Graph-Based Fraud Ring and Mule Account Detection Platform

An end-to-end financial transaction intelligence system combining traditional machine
learning, graph analytics, graph neural networks, hybrid fraud scoring, simulated
transaction monitoring, and (optionally) AWS deployment.

> **Scope note:** This is a research / portfolio system built on public and synthetic
> datasets. It does not connect to real payment networks, does not block real
> transactions, and makes no claims of PCI DSS compliance or production-bank
> certification. Decisions are `ALLOW`, `REVIEW`, or `SIMULATED_HOLD` only.

## Problem

A transaction can look legitimate in isolation but suspicious in context: many
accounts funneling money into one account, funds being redistributed onward,
accounts sharing devices or attributes, money moving through chains of
intermediaries. Row-based classifiers miss these coordinated patterns.

This platform combines:

- **Transaction-level ML** — conventional classifiers (logistic regression, random
  forest, XGBoost) on engineered transaction features.
- **Graph analytics** — degree/volume/centrality/community features over
  account-transfer and heterogeneous transaction-attribute graphs.
- **Graph ML** — GraphSAGE and GAT (PyTorch Geometric) for account- and
  transaction-level classification.
- **Hybrid scoring** — a calibrated combination of tabular and graph risk signals
  producing a final risk score, risk category, decision, and reason codes.
- **Operations** — FastAPI backend, PostgreSQL persistence, alert lifecycle,
  Streamlit investigation dashboard, MLflow model lifecycle, simulated event
  streaming, Docker, and optional AWS/Terraform deployment.

## Datasets

| Dataset | Role | Key limitation |
|---|---|---|
| PaySim (Kaggle `ealaxi/paysim1`) | Primary account-transfer graph + transaction classification | Synthetic; no device/IP links; no mule/ring labels; `isFraud` is a transaction label only |
| IEEE-CIS Fraud Detection (Kaggle competition) | Heterogeneous transaction-attribute graph | Attributes are relationship signals, not verified identities |
| ULB Credit Card Fraud | Independent tabular benchmark only | PCA features; no identities — no graph built from it |
| Controlled synthetic generator | Fraud-ring / mule ground truth (`is_mule_account`, `fraud_ring_id`, `entity_role`, `scenario_id`) | Synthetic by definition; results labelled as such |

Datasets are never merged into one training set. Each has its own adapter to a
canonical schema.

## Architecture (high level)

```
Raw datasets ──> Ingestion ──> Validation (Pandera) ──> Canonical Parquet
      │                                                    │
      ├──> Transaction features ──> Tabular models ──> tx fraud prob
      │                                                    │
      ├──> Graph construction (NetworkX / PyG) ──> Graph features
      │         │                                    │ GNN (GraphSAGE/GAT)
      │         └──> Community / mule detection       │
      │                                                    ▼
      └──────────────────────────────> Hybrid risk engine
                                                  │
                                    FastAPI ──> PostgreSQL ──> Alerts ──> Streamlit
                                                  │
                              MLflow (experiments/registry) + monitoring
```

See `docs/architecture/system_design.md` and `docs/architecture/data_flow.md`.

## Repository layout

```
configs/            YAML configuration (data, models, graph, risk, app)
data/               raw / interim / processed / synthetic  (git-ignored)
notebooks/          EDA and analysis notebooks
reports/            data-quality, experiment, evaluation, monitoring reports
artifacts/          trained models, preprocessors, embeddings (git-ignored)
src/fraud_platform/ the actual package (created per-milestone, no empty files)
scripts/            CLI entry points (download, ingest, train, build_graph, ...)
tests/              unit / integration / contract / e2e
dashboard/          Streamlit app
infrastructure/     Terraform (AWS, deferred until credentials + approval)
docs/               architecture, datasets, models, api, deployment, decisions
```

## Setup

Requires Python 3.12 (torch / PyTorch Geometric compatibility) and `uv`.

```bash
cd D:\MuleFraud
uv venv --python 3.12 .venv
uv pip install -e ".[dev]"        # or: .venv\Scripts\activate && pip install -e ".[dev]"
```

Kaggle datasets require `~/.kaggle/kaggle.json` (see `docs/datasets/dataset_strategy.md`).

## Testing & quality

```bash
pytest          # unit + integration tests
ruff check .    # lint
```

## Milestones

Tracked in `docs/operations/milestone_checklist.md`. Implemented strictly in
order; each milestone is reviewed before the next begins.
