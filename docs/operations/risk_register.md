# Risk Register & Technical Risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| 1 | Kaggle credentials missing / IEEE-CIS terms not accepted | M2 blocked for remote datasets | Manual drop-in to `data/raw/` supported; PaySim+synthetic suffice for M3–M8 core |
| 2 | Python 3.13 vs torch/PyG wheel compatibility | M7 install failures | Python 3.12 venv via `uv`; CPU wheels pinned at install time |
| 3 | No Docker / Docker Desktop | M9 Postgres, M13 compose blocked | SQLAlchemy + SQLite dev fallback; document Docker path for user to enable |
| 4 | PaySim 6.36M rows × graph algorithms | Memory/time | Chunked ingestion; centrality on sampled snapshots; degree/volume via polars-style aggregations |
| 5 | IEEE-CIS high-cardinality attributes | Exploded graph | Cardinality thresholds (min_support / max_fraction); field-namespaced keys |
| 6 | Extreme imbalance (~0.13% PaySim fraud) | Misleading accuracy | PR-AUC primary; class weights; Precision@K; threshold on validation only |
| 7 | Temporal leakage via graph features | Invalid results | Snapshot cutoffs enforced in schema; tests assert `event_time < cutoff` |
| 8 | Proxy-label overclaiming (PaySim "mule" labels) | Wrong conclusions | Explicit `proxy` naming; mule/ring metrics only on synthetic ground truth |
| 9 | AWS cost runaway | Bill shock | No `terraform apply`/boto3 resource creation without explicit approval; cost estimates documented first |
| 10 | Windows path/shell quirks | Script failures | `pathlib` everywhere; Git Bash compatible commands; `.venv` activation documented |
| 11 | MLflow/Streamlit heavy deps slow installs | Session time | Deps added per-milestone, not upfront |
| 12 | PyG neighbor sampling API churn across versions | M7 breakage | Pin verified versions; record in `docs/decisions/` |
