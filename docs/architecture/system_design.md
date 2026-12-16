# System Design

## Goals and constraints

The platform estimates suspicious transaction, account, and community risk so an analyst can prioritize review. It is a research/demo system, not a real payment authorization system. PaySim and IEEE-CIS do not contain confirmed mule or ring labels; those tasks are evaluated on controlled synthetic ground truth, while PaySim account labels are clearly called proxies.

Data sources remain separate. Transaction model inputs are allowlisted, identifiers and target labels are excluded, and graph snapshots for a prediction at time `T` include only events with `event_time < T`.

## Components

| Component | Responsibility | Local choice |
|---|---|---|
| Data | Dataset adapters, schema checks, manifests, canonical Parquet | Pandas, Polars, Pandera |
| Transaction ML | Time splits, imbalanced classifiers, threshold/evaluation reports | scikit-learn, XGBoost |
| Graph | Transfer and transaction-attribute topology, cutoff snapshots | NetworkX |
| Graph analytics | Account activity, centrality, multi-hop, Louvain communities | NetworkX |
| Graph ML | Account-level GraphSAGE/GAT experiments | PyTorch Geometric |
| Hybrid risk | Fuse model and graph signals; category, decision, reasons | Transparent weighted policy; optional isotonic calibration |
| API and storage | Scoring boundary, idempotency, alert review | FastAPI, SQLAlchemy, Alembic, SQLite/PostgreSQL |
| Dashboard | Transaction and graph investigation, alert review, reports | Streamlit, Plotly |
| MLOps | Experiment metrics/artifacts, candidate gates, rollback | MLflow and local version pointer |
| Streaming | Local replay; optional cloud producer adapter | asyncio queue; Kinesis `PutRecord` |

```mermaid
flowchart LR
  RAW[Dataset files] --> ING[Adapter + validation]
  ING --> CAN[Canonical Parquet]
  CAN --> TX[Tabular features / models]
  CAN --> GRAPH[Graph construction / snapshots]
  GRAPH --> GA[Analytics / communities]
  GRAPH --> GNN[GraphSAGE / GAT]
  TX --> HY[Hybrid risk policy]
  GA --> HY
  GNN --> HY
  HY --> API[FastAPI]
  API --> DB[(SQLite / PostgreSQL)]
  DB --> ALERT[Alert review]
  API --> DASH[Streamlit]
```

## Key decisions

- **NetworkX locally:** makes graph logic inspectable and reproducible at the project’s current scale. Full PaySim graphs can exceed local memory; the builder therefore consumes canonical Parquet and reports resource use indirectly through graph size. Larger deployments need sampling or a managed graph adapter.
- **PyG for graph learning:** provides standard neighborhood aggregation and attention operators. GNN experiments use a chronological graph snapshot and are separate from row-based baselines.
- **SQLAlchemy across SQLite and PostgreSQL:** local development needs no database service; PostgreSQL is configured for Compose. Alembic versions the schema.
- **No automatic score hold:** decisions are `ALLOW`, `REVIEW`, and `SIMULATED_HOLD`. The latter is a simulated disposition only.
- **Cloud adapters are opt-in:** Terraform defaults to zero resources; no cloud resource creation occurs during local development.

## Failure handling

- Missing or corrupt input fails ingestion with a quality report; rejected rows are persisted when row-level failures can be identified.
- A missing graph snapshot blocks graph-backed dashboard views and returns a clear API response.
- Duplicate transaction IDs or idempotency keys return the persisted score instead of creating another alert.
- Alert status changes are validated and appended to review history.
- Missing MLflow does not prevent local model artifact saving; failed model packaging does not mark a model promoted.
- Streaming retries transient failures and records exhausted events in a failure list; graph state updates only after scoring succeeds.

## Known limits

Graph risk heuristics and connected-community structure are weak on some synthetic scenarios; measured reports are retained without claiming production quality. Synthetic GNN holdout cohorts are small. The API accepts an upstream model probability and currently does not construct features or load a classifier itself. Authentication, external alert delivery, load testing, and production security hardening are not implemented.
