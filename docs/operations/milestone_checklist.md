# Milestone Checklist

Status legend: `[ ]` pending · `[~]` in progress · `[x]` done (with evidence)

## M0 — Requirements & architecture
- [x] README.md
- [x] docs/architecture/system_design.md
- [x] docs/architecture/data_flow.md
- [x] docs/architecture/graph_schema.md
- [x] docs/datasets/dataset_strategy.md
- [x] docs/operations/risk_register.md
- [x] This checklist

## M1 — Environment & repository
- [ ] Python 3.12 venv via uv
- [ ] pyproject.toml (core deps)
- [ ] src/fraud_platform skeleton (real modules only)
- [ ] configs/, .env.example, .gitignore, Makefile
- [ ] pytest baseline green · ruff clean
- [ ] git init + initial commit

## M2 — Dataset acquisition & data engineering
- [ ] scripts/download_data.py (Kaggle API, manifest + sha256)
- [ ] PaySim → canonical parquet + validation report
- [ ] IEEE-CIS adapter (pending Kaggle terms acceptance)
- [ ] ULB adapter (independent benchmark)
- [ ] Synthetic fraud-ring generator + ground truth
- [ ] Reproducibility: identical rerun → identical manifest hash

## M3 — EDA & transaction ML (PaySim)
- [ ] EDA notebook + written findings
- [ ] Chronological splits on `step`
- [ ] Leakage-safe feature pipeline
- [ ] LR / RF / XGBoost / IsolationForest comparison
- [ ] Threshold tuning on validation; PR-AUC/ROC-AUC/P@K report
- [ ] Saved artifacts + evaluation report

## M4 — Graph construction
- [ ] Canonical graph schema implemented
- [ ] PaySim account multigraph + transaction-centric heterograph
- [ ] IEEE-CIS heterogeneous graph (if data available)
- [ ] Reproducible snapshots + visualization

## M5 — Graph analytics & features
- [ ] Degree/volume/centrality/community/multi-hop features
- [ ] Temporal leakage checks on feature tables

## M6 — Fraud-ring & mule detection
- [ ] Synthetic ring recovery metrics vs ground truth
- [ ] PaySim proxy-label account experiment (documented as proxy)
- [ ] Community risk scoring

## M7 — Graph neural networks
- [ ] PyG datasets; GraphSAGE + GAT trained/evaluated
- [ ] Comparison vs graph-feature XGBoost on identical splits

## M8 — Hybrid risk modelling
- [ ] Fusion of tx + graph signals; calibration; risk categories; reason codes

## M9 — Backend & database
- [ ] FastAPI endpoints per spec; SQLAlchemy/Alembic; idempotency; alerts/review

## M10 — Dashboard
- [ ] Streamlit 7-page investigation app on real data

## M11 — MLOps
- [ ] MLflow tracking/registry; promotion/rollback docs; drift report

## M12 — Streaming
- [ ] Replay simulator; local async consumer; idempotency; Kinesis adapter stub

## M13 — Docker & CI/CD
- [ ] Dockerfiles, compose, GitHub Actions (blocked: Docker Desktop not installed)

## M14–17 — AWS
- [ ] Deferred: requires credentials + per-resource cost approval
