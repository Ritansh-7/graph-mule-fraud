# Security and governance notes

## Implemented local safeguards

- Raw datasets, artifacts, local databases, `.env`, and credentials are excluded from Git.
- Request schemas enforce lengths, finite numeric fields, probability ranges, and nonnegative amounts.
- Model bundles are local trusted joblib artifacts with SHA-256 verification; versions are immutable and registry promotion verifies the artifact checksum.
- API logs contain request IDs, route templates, status, and latency only. Feature vectors and card dataset rows are not logged.
- Docker application processes run as a non-root user; Compose ports bind to loopback.
- API scores and analyst review changes are persisted; prediction audit rows exclude raw features.
- CI runs unit/integration tests, Ruff, dependency audit, Bandit, and a local Docker build.

## Limits before any real financial use

The dataset has anonymized PCA features and contains no real card numbers or customer identities. Do not add real payment data to this demo. TLS termination, production secrets, rate limiting, least-privilege deployment IAM, network segmentation, database backups/retention, dependency remediation workflow, load testing, incident response, and independent security review remain deployment work. This project is not PCI-certified or a regulatory compliance implementation.
