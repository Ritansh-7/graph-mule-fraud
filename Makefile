# Fraud Platform — developer commands
# Requires: uv (or an activated .venv with Python 3.12)

VENV := .venv
PY   := $(VENV)/Scripts/python.exe
ifeq ($(OS),Windows_NT)
    PY := $(VENV)\Scripts\python.exe
endif

.PHONY: setup test lint migrate run-api run-dashboard eda eda-ulb train-ulb train-decision-tree compare-imbalance export-ulb-model analyze-ulb-errors simulate-delayed-labels build-graph build-transaction-graph evaluate-synthetic evaluate-paysim train-gnn train-ieee-hetero-gnn replay clean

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

migrate:
	$(PY) -m alembic upgrade head

format:
	$(PY) -m ruff format .
	$(PY) -m ruff check --fix .

run-api:
	$(PY) -m uvicorn fraud_platform.api.main:app --reload --port 8000

run-dashboard:
	$(PY) -m streamlit run dashboard/app.py

eda:
	$(PY) scripts/eda.py --dataset paysim

eda-ulb:
	$(PY) scripts/eda_ulb.py

train-ulb:
	$(PY) scripts/train_model.py --dataset ulb

train-decision-tree:
	$(PY) scripts/train_decision_tree.py --dataset ulb

compare-imbalance:
	$(PY) scripts/compare_imbalance.py

export-ulb-model:
	$(PY) scripts/export_model_bundle.py --dataset ulb --model xgboost --version ulb-xgboost-local-v1

analyze-ulb-errors:
	$(PY) scripts/analyze_errors.py --dataset ulb --model xgboost

simulate-delayed-labels:
	$(PY) scripts/simulate_delayed_labels.py --model xgboost --delay-seconds 3600

build-graph:
	$(PY) scripts/build_graph.py --dataset synthetic

build-transaction-graph:
	$(PY) scripts/build_graph.py --dataset paysim --transaction-centric

evaluate-synthetic:
	$(PY) scripts/evaluate_synthetic.py

evaluate-paysim:
	$(PY) scripts/evaluate_paysim_accounts.py

train-gnn:
	$(PY) scripts/train_gnn.py --dataset synthetic

train-ieee-hetero-gnn:
	$(PY) scripts/train_ieee_hetero_gnn.py

replay:
	$(PY) scripts/replay_stream.py --dataset synthetic --limit 500

clean:            ## remove caches (NOT data/artifacts)
	rm -rf .pytest_cache .ruff_cache __pycache__ src/**/__pycache__ tests/**/__pycache__
