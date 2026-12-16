# Data Flow

## Batch pipeline

```text
Public/local CSV or controlled generator
    -> dataset adapter and schema validation
    -> rejected-row Parquet + quality report
    -> canonical transactions Parquet and provenance manifest
    -> transaction features and chronological train/validation/test partitions
    -> model reports, local artifacts, optional MLflow run
    -> graph build and cutoff-indexed account/community features
    -> optional GNN and graph-feature comparisons
```

Each source has an independent canonical dataset directory. Dataset-specific IDs are namespaced; the system never links customers across unrelated datasets.

## Prediction-time graph semantics

For a transaction observed at `T`, a feature snapshot contains edges strictly before `T`. Events at the same timestamp are scored from the same prior state. The current event is added to streaming graph state after its score has been produced. Snapshots record the cutoff so leakage can be audited.

The tabular PaySim velocity counts use only earlier time steps. The model feature selector excludes account identifiers, labels, synthetic ring IDs, existing rule flags, and raw attribute dictionaries.

## API scoring path

```text
POST /predict or /transactions/score
    -> load-once model inference or validate caller-supplied probability
    -> idempotency lookup
    -> hybrid fusion, category, decision, and reason codes
    -> persist probability, score, model version, audit entry, and optional NEW alert
    -> response
```

`/predict` loads an exported model bundle once at process startup; its SHA-256, feature contract, and validation-selected threshold are checked from sidecar metadata. `/transactions/score` remains available to upstream callers. SQLite is the native local default; PostgreSQL is enabled by Compose. Alembic migrations create and upgrade the schema.

## Simulated streaming path

```text
Canonical event replay in timestamp order
    -> local async queue
    -> validate and deduplicate event ID
    -> score against prior graph state
    -> persist/result callback
    -> graph update after successful score
    -> retry transient errors; record exhausted failures
```

`KinesisPublisher` is an optional producer adapter. No queue, stream, Lambda, or AWS resource is created by the local replay command.
