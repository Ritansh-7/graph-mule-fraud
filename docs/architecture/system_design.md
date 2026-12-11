# System Design

## 1. Design goals

1. Detect suspicious transactions, mule-account candidates, and coordinated
   fraud rings — not just isolated fraud rows.
2. Be honest about what the data supports: PaySim has no mule/ring labels;
   only the synthetic dataset provides ground truth for those tasks.
3. Run fully locally; AWS is an optional deployment target behind interfaces.
4. Prevent data leakage: chronological splits, prediction-time graph cutoffs,
   preprocessors fit on train only.
5. Be reproducible: manifests, checksums, seeds, versioned configs.

## 2. Component architecture

```
┌──────────────────────────── DATA ENGINEERING ────────────────────────────┐
│ ingestion → schema validation (Pandera) → cleaning → canonical Parquet   │
│ dataset adapters: paysim | ieee_cis | ulb | synthetic                    │
└──────────────────────────────────────────────────────────────────────────┘
        │                                    │
        ▼                                    ▼
┌── TRANSACTION ML ──┐            ┌── GRAPH ENGINEERING ──────────────────┐
│ features (temporal,│            │ canonical node/edge schema            │
│ velocity, balances)│            │ PaySim account graph (DiGraph multi)  │
│ LR / RF / XGB / IF │            │ IEEE-CIS heterogeneous attr graph     │
└─────────┬──────────┘            │ snapshots with cutoff timestamps      │
          │                       └──────────────┬─────────────────────────┘
          │                                      ▼
          │                        ┌── GRAPH ANALYTICS ────────────────────┐
          │                        │ degree/volume/centrality/community   │
          │                        │ fan-in/out, multi-hop exposure       │
          │                        │ Louvain / connected components       │
          │                        └──────────────┬─────────────────────────┘
          │                                       ▼
          │                        ┌── GRAPH ML (PyG) ─────────────────────┐
          │                        │ GraphSAGE, GAT; node & edge tasks    │
          │                        └──────────────┬─────────────────────────┘
          ▼                                       ▼
┌──────────────────── HYBRID RISK ENGINE ──────────────────────────────────┐
│ tx prob + origin/dest account risk + graph risk + community risk        │
│ → calibrated meta-model / justified policy → score, category, decision, │
│   reason codes                                                          │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   ▼
┌── BACKEND ──────────────────────────────────────────────────────────────┐
│ FastAPI: /score, /transactions, /accounts, /fraud-rings, /alerts,       │
│ /models/version, /health, /ready                                        │
│ Service layer → repository layer → PostgreSQL (SQLAlchemy 2.x + Alembic) │
│ Idempotency keys, alert lifecycle NEW→IN_REVIEW→CONFIRMED/CLEARED/       │
│ ESCALATED, review history                                               │
└──────────────────────────────────┬───────────────────────────────────────┘
                                   ▼
┌── PRESENTATION / OPS ───────────────────────────────────────────────────┐
│ Streamlit dashboard (overview, tx explorer, account risk, graph         │
│ investigation, ring investigation, alerts, monitoring)                  │
│ MLflow: experiments, registry, promotion/rollback                        │
│ Evidently: drift; Prometheus/Grafana optional; CloudWatch on AWS        │
└──────────────────────────────────────────────────────────────────────────┘
┌── STREAMING (simulated) ────────────────────────────────────────────────┐
│ replay simulator → local queue/Kinesis adapter → async consumer →       │
│ idempotent scoring + async graph-state update (no self-leakage)         │
└──────────────────────────────────────────────────────────────────────────┘
```

## 3. Key design decisions

| Decision | Choice | Rationale / alternative rejected |
|---|---|---|
| Graph store (local) | NetworkX | Simple, in-memory, sufficient for ~100k accounts; Neptune is remote-only and adds cost/latency. Interface isolates swap. |
| Graph store (AWS) | Amazon Neptune | Managed, serverless-ish, Gremlin/OpenCypher; used only via adapter. |
| GNN framework | PyTorch Geometric | Spec primary; DGL optional later. PyG has native heterogeneous + neighbor sampling. |
| Tabular GBM | XGBoost | Strong PR-AUC on imbalance, `scale_pos_weight`, native missing handling. |
| Validation | Pandera | Declarative schema + checks integrated with pandas; Pydantic reserved for API boundaries. |
| DB | PostgreSQL (prod) / SQLite (dev fallback) | Spec requires Postgres; Docker absent locally → SQLAlchemy dialect keeps both possible. |
| Streaming local | In-process asyncio queue adapter | Testable without AWS; Kinesis adapter behind same interface. |
| Serving | FastAPI + uvicorn | Async, Pydantic schemas, auto OpenAPI docs. |
| Dashboard | Streamlit + Plotly + pyvis/graphviz | Fast iteration; graph viz limited to neighbourhoods. |
| MLOps | MLflow | Tracking + registry + artifacts in one; SageMaker registry deferred (cost). |
| IaC | Terraform | Spec; only written, never applied without approval. |

## 4. Separation of concerns

- `data/` — ingestion, validation, adapters, canonical schemas. No model code.
- `features/` — transaction/temporal/account feature pipelines. Pure functions of
  historical data only.
- `models/` — training, evaluation, inference. No I/O outside artifact load/save.
- `graph/` — schema, construction, analytics, communities, gnn, storage, snapshots.
- `hybrid/` — fusion, calibration, decision engine. Consumes model outputs only.
- `api/` — HTTP layer only; all logic in services/repositories.
- `database/` — ORM models, repositories, migrations. No business rules.
- `alerts/` — alert rules + review workflow.
- `streaming/` — event schema, simulator, producer/consumer, cloud adapters.
- `monitoring/` — drift + metrics.
- `cloud/aws/` — boto3/Terraform-facing adapters only.

## 5. Failure modes & mitigations

| Failure | Mitigation |
|---|---|
| Duplicate/late events | Idempotency keys on transaction_id + event_id; consumer dedupe table. |
| Model artifact missing/corrupt | Startup health check `/ready` fails loudly; version endpoint exposes loaded version. |
| Graph too large for memory | Snapshot sampling, neighborhood-limited queries, chunked construction. |
| Extreme class imbalance | PR-AUC primary metric, class weights, threshold on validation only. |
| Label leakage via graph | All graph features computed on snapshots with `event_time < prediction_time`. |
| Kaggle download fails | Manifest records expected checksum; re-runnable script; manual drop-in supported. |
| DB unavailable | API returns 503 on `/ready`; repositories isolated for test doubles. |

## 6. Scalability path

Local NetworkX handles the PaySim account graph (~8k origins). For larger graphs:
snapshot subgraph extraction → PyG `NeighborLoader` mini-batches → optional Neptune
for persisted graph queries. No Kafka/K8s/Redis — unjustified at this scale.
