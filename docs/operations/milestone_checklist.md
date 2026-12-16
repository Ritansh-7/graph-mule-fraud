# Milestone Checklist

Status: `[ ]` pending, `[~]` partly complete or externally blocked, `[x]` implemented with local evidence.

## M0 — Requirements and architecture

- [x] README and project plan
- [x] System design, data flow, graph schema, dataset strategy, risk register

## M1 — Environment and repository

- [x] Python 3.12.13 virtual environment via uv
- [x] Core dependencies, source package, configuration, Makefile, and ignore rules
- [x] Git history exists (prior commit `25da4f1`)
- [x] Unit baseline and Ruff lint/format checks; current results are recorded in the implementation summary

## M2 — Dataset acquisition and data engineering

- [x] Kaggle downloader, checksummed manifests, safe IEEE-CIS zip extraction
- [x] PaySim canonical ingestion and Pandera/quality report (200,000-row local sample)
- [x] IEEE-CIS train files ingested and validated in full (590,540 transactions; test split excluded); source checksums and identity match coverage recorded
- [x] Kaggle ULB `creditcard.csv` ingested: 284,807 rows, 492 frauds, no missing values; customer.csv excluded because it is unrelated and has no transaction fraud labels
- [x] Seeded synthetic generator, account/transaction target fields, manifest checksums
- [x] Synthetic generation is deterministic for a fixed seed

## M3 — EDA and transaction ML

- [x] Reproducible EDA report, data dictionary, plots, and notebook for ULB and PaySim
- [x] IEEE-CIS full-source EDA, field/source notes, and visual report; XGBoost versus heterogeneous GraphSAGE evaluated on a shared deterministic temporal sample
- [x] Chronological PaySim and ULB splitting
- [x] Leakage-safe feature allowlist and prior-time activity features
- [x] Logistic Regression, Decision Tree, Random Forest, XGBoost, and Isolation Forest trained and evaluated on the chronological ULB holdout; PaySim results retained
- [x] Validation-selected threshold and PR-AUC, ROC-AUC, Precision@K, operating-point, imbalance, and holdout error reports
- [x] Local model artifacts, MLflow metric/artifact runs, unpromoted model candidates
- [x] IEEE-CIS XGBoost registered and exported as a checksum-verified unpromoted API serving candidate

## M4 — Graph construction

- [x] Account-transfer multigraph and account→transaction→account graph builder
- [x] IEEE-CIS transaction-attribute graph builder with field namespacing/support rules
- [x] Strict pre-cutoff snapshots and saved account/community feature tables
- [x] Dashboard transaction-neighborhood visualization
- [x] IEEE-CIS transaction-attribute graph exercised through a leakage-aware chronological sample experiment; no account-transfer relationships were inferred

## M5 — Graph analytics and features

- [x] Degree, volume, fan-in/out, PageRank, tractable betweenness, reciprocal neighbors, two-hop reach
- [x] Louvain community assignments and community risk report
- [x] Equal-timestamp and strict-cutoff leakage tests

## M6 — Fraud-ring and mule detection

- [x] Synthetic ring-pair recovery metrics and mule-candidate evaluation
- [x] PaySim future fraud-involvement proxy evaluation, labeled as a proxy
- [x] Community risk and account heuristic scores
- [~] Current heuristic results are weak; see synthetic and PaySim evaluation reports. Do not treat as a validated detector.

## M7 — Graph neural networks

- [x] PyTorch Geometric GraphSAGE and GAT models
- [x] Chronological account-cohort training/evaluation and graph-feature XGBoost comparison
- [x] IEEE-CIS heterogeneous transaction GraphSAGE trainer with training-only attribute vocabulary and leakage-safe holdout links
- [x] IEEE-CIS heterogeneous GraphSAGE trained/evaluated on a deterministic 20,000-row sample; full-scale and multi-seed validation remain
- [~] Latest run uses a small synthetic graph; multi-seed and larger-data validation remains before drawing model conclusions

## M8 — Hybrid risk modelling

- [x] Tabular/graph weighted fusion, categories, decisions, reason codes
- [x] Optional validation-only isotonic calibration helper and API artifact loading
- [~] A calibration artifact has not been fitted; current scores use the uncalibrated weighted policy

## M9 — Backend and database

- [x] FastAPI health/readiness, trained-model `/predict` and `/predict/batch`, score, transaction, account, ring, model-version, alert, and review-history routes
- [x] SQLAlchemy schema and initial Alembic migration; SQLite tested, PostgreSQL configured for Compose
- [x] Transaction/idempotency persistence and alert lifecycle/review audit
- [x] API integration test for scoring, replay, alert creation, and review history

## M10 — Dashboard and investigation

- [x] Seven dashboard areas: overview, transactions, account profile, graph neighborhood, communities, alerts, model and data-quality reports
- [x] Streamlit server started headlessly and returned HTTP 200 from its health endpoint; visual browser review remains

## M11 — MLOps and monitoring

- [x] MLflow run/metric/artifact logging
- [x] Local candidate registry, validation gate, explicit promotion and rollback
- [x] PSI drift comparison utility, Prometheus API counters, provisioned Prometheus/Grafana local dashboards, and local API availability/input-rate/latency alert rules
- [x] Gmail OAuth alert sender, local refresh-token setup flow, and dashboard notification status indicator
- [~] Gmail OAuth consent and local credentials still need user setup; production drift baseline and sustained live monitoring remain unconfigured

## M12 — Streaming

- [x] Async local replay, event-ID deduplication, retry/failure recording, post-score graph update
- [x] Kinesis `PutRecord` adapter implemented
- [~] Kinesis/AWS behavior not exercised without an AWS account and stream

## M13 — Docker and CI/CD

- [x] Dockerfile, Compose services (PostgreSQL, MLflow, API, dashboard, Prometheus, Grafana), `.dockerignore`, GitHub Actions workflow
- [~] Docker build/Compose not run; Docker Desktop was unavailable in the authoring environment

## M14–M17 — AWS and final production-style validation

- [~] Opt-in Terraform foundation for encrypted S3, Kinesis, Glue, Athena, ECR, and CloudWatch
- [ ] Neptune, ECS/Fargate, RDS, SageMaker/Lambda integration, IAM/networking, and cost alarms
- [ ] No AWS resources were applied; deployment requires a separate explicit cost/deployment review
- [ ] Load, security, production graph, and cloud end-to-end validation

## Latest local verification (2026-12-11)

- `pytest -q`: 30 passed (including model serving, registry integrity, API audit persistence, and graph tests).
- Ruff lint passed; Ruff format check passed (80 files checked).
- PaySim EDA summary generated from the local 200,000-row canonical sample: 147 positives (0.0735%); no mule or ring labels are available in that source.
- PaySim LR, RF, XGBoost, and Isolation Forest trained; model-specific holdout metrics are in `docs/models/modeling.md` and `reports/experiments/paysim/`.
- Synthetic GraphSAGE/GAT/graph-feature XGBoost comparison trained for 50 epochs; cohort evidence and limitations are in `docs/models/modeling.md`.
- Local stream replay: 500/500 events processed, 0 failures.
- Synthetic transaction-centric graph: 10,935 nodes and 20,750 edges.
- Streamlit health endpoint returned HTTP 200. Docker and Terraform CLI are not installed; Compose and AWS plans remain unexecuted.
- ULB holdout benchmark and selected-model artifact are documented in `docs/models/modeling.md`; the model-serving bundle is versioned with a dataset hash and artifact integrity check.
- Local ULB API inference, batch inference, prediction audit persistence, and request-ID behavior are covered by serving API tests.
- Security dependency audit reported no known dependency vulnerabilities; local project package was not available from the package index. Container/security deployment checks remain gated on Docker availability.
- Bandit source scan completed without findings.
- Model-registry promotion now verifies the artifact at its registered candidate path; the test suite covers promotion, rollback, immutable versions, and tamper rejection.
