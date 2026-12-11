# Fraud Platform — developer commands
# Requires: uv (or an activated .venv with Python 3.12)

VENV := .venv
PY   := $(VENV)/Scripts/python.exe
ifeq ($(OS),Windows_NT)
    PY := $(VENV)\Scripts\python.exe
endif

.PHONY: setup test lint run-api run-dashboard clean

setup:            ## create venv + install package with dev extras
	uv venv --python 3.12 $(VENV)
	uv pip install --python $(PY) -e ".[dev,data]"

test:             ## run pytest (excludes slow full-dataset tests)
	$(PY) -m pytest

test-slow:        ## include slow tests
	$(PY) -m pytest -m ""

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

run-api:
	$(PY) -m uvicorn fraud_platform.api.main:app --reload --port 8000

run-dashboard:
	$(PY) -m streamlit run dashboard/app.py

clean:            ## remove caches (NOT data/artifacts)
	rm -rf .pytest_cache .ruff_cache __pycache__ src/**/__pycache__ tests/**/__pycache__
