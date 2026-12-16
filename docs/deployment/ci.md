# CI and container build

The GitHub Actions workflow in `.github/workflows/ci.yml` runs on pushes and pull requests. It installs the Python project and optional local service extras, then runs Ruff lint/format checks, pytest, `pip-audit`, Bandit, and a local Docker image build. CI builds only; there is no image push or deployment job.

Run the same Python checks locally:

```powershell
uv run --active ruff check .
uv run --active ruff format --check .
uv run --active pytest
uv run --active pip-audit
uv run --active bandit -q -r src
```

The container build can be checked with `docker build --tag fraud-platform:local .` when Docker is installed. This environment lacks Docker, so that build and the Compose stack are configured but not executed here. CI dependency auditing may identify newly disclosed issues after a package release; review the report and update the affected dependency before merging. AWS publishing/deployment is deliberately outside this workflow.
