# Data Flow

## Batch pipeline (training / backfill)

```
Kaggle / local CSV
   │  scripts/download_data.py  (kaggle API → data/raw/<dataset>/)
   ▼
Raw CSV (immutable, checksummed in manifest)
   │  ingest → validate (Pandera schema + quality checks)
   │      rejected rows → reports/data_quality/<dataset>_rejected.parquet + reasons
   ▼
Canonical transactions.parquet  (data/interim/<dataset>/)
   │  feature engineering (temporal features use only past rows)
   ▼
features.parquet  (data/processed/<dataset>/)
   │                    │
   ▼                    ▼
Tabular train/     Graph construction → snapshots (cutoff-indexed)
eval/test split    → graph feature tables → PyG datasets
   │                    │
   ▼                    ▼
Model training ──> MLflow logging ──> artifacts/models/
   │
   ▼
Evaluation reports (reports/evaluations/) → threshold + risk config (configs/risk/)
```

## Online (simulated) pipeline

```
Event simulator (replays historical tx in step order, marks simulated=true)
   │  stable event_id = hash(source_dataset, source_txn_id)
   ▼
Producer ──local queue──> Consumer
                              │ validate → idempotency check → score
                              │   (tx model + account/graph risk from
                              │    snapshot as of event_time)
                              ▼
                    persist transaction + prediction
                              │ risk >= threshold → create alert (NEW)
                              ▼
                    async graph-state update (applied AFTER scoring,
                    so a transaction never sees itself — no self-leakage)
```

## Scoring request path (FastAPI)

```
POST /api/v1/transactions/score
  → Pydantic validation → idempotency lookup
  → feature build (historical only) → tabular model → account risk lookup
  → graph risk lookup (precomputed snapshot features) → hybrid engine
  → persist prediction → maybe create alert → response with reason codes
```

## Temporal correctness rules

1. All rolling/velocity features are computed with `shift(1)`-style history —
   a row never sees its own or future values.
2. Splits are chronological on `step`/`Time`: train < validation < test.
3. Graph snapshots are tagged with a cutoff; features for prediction at time T
   use edges with `event_time < T` only.
4. Community detection and centrality run on frozen snapshots, never on the
   "final" graph when scoring historical rows.
5. Preprocessors (scalers, encoders) are fit on the training partition only.
