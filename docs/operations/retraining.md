# Local retraining and rollback

## Train a candidate

The training command fits supervised baselines on the chronological 70/15/15 split. It fits preprocessing on training rows only, selects thresholds on validation, and evaluates the holdout once. Run:

```powershell
uv run --active python scripts/ingest_data.py --dataset ulb
uv run --active python scripts/train_model.py --dataset ulb
uv run --active python scripts/train_decision_tree.py --dataset ulb
uv run --active python scripts/compare_imbalance.py
```

The experiment outputs go to `reports/experiments/ulb/`, artifacts to `artifacts/models/ulb/`, and MLflow runs to the configured tracking store. Candidate registration does not promote or serve a model. The imbalance script resamples only the training partition.

## Approve and export

Review the candidate report, data hash, validation threshold trade-offs, holdout results, and error-analysis CSV. Set a project-appropriate PR-AUC acceptance criterion; the CLI requires that criterion explicitly:

```powershell
uv run --active python scripts/manage_model.py promote --name ulb_xgboost --version <registered-version> --minimum-pr-auc 0.80
uv run --active python scripts/export_model_bundle.py --dataset ulb --model xgboost --version ulb-xgboost-v2
```

The export is immutable and includes the model SHA-256, feature contract, dataset hash, validation metrics, and chosen threshold. Set `FRAUD_MODEL_PATH` in `.env` to the exported artifact. A deliberate `FRAUD_MODEL_THRESHOLD` override is available for policy testing; record the rationale and do not tune it on test rows. Restart the API to load a new bundle. Training never changes the running model.

## Rollback

The local registry keeps the prior production pointer. Roll it back with:

```powershell
uv run --active python scripts/manage_model.py rollback --name ulb_xgboost
```

Point `FRAUD_MODEL_PATH` back to the prior immutable artifact and restart the API. Confirm `/ready`, `/model-info`, and a known test prediction before routing traffic. This is a local demonstration workflow; it does not automate production rollout.
