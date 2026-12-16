# Dataset Strategy

Datasets are independent experiments. They are not merged, and identifiers are never inferred across sources.

| Dataset | Use | Limit |
|---|---|---|
| PaySim | Account transfers, transaction classifier, future fraud-involvement proxy | Synthetic mobile-money simulation; no true mule/ring labels or devices |
| IEEE-CIS | Transaction-attribute graph and transaction classification | Kaggle competition terms required; attributes are not verified identities |
| ULB Credit Card Fraud | Independent tabular benchmark | PCA features do not reveal accounts or counterparties; no graph |
| Controlled synthetic | Ring/mule detection and recovery metrics | Results are synthetic and must be labeled as such |

## PaySim

`nameOrig` and `nameDest` become graph nodes only. `isFlaggedFraud` is excluded as a rule-derived leakage feature. `isFraud` labels transactions; accounts touched by fraud are only a proxy target, not confirmed mules. `step` drives chronological splits and graph cutoffs. `M`-prefixed destinations are represented as merchants according to the dataset convention.

## IEEE-CIS

`train_transaction.csv` is optionally left-joined to `train_identity.csv` on `TransactionID`. Missing identity rows remain missing. Card, device, address, email, and other selected fields become namespaced transaction-attribute relations after support/prevalence filtering. No account-to-account transfer is fabricated. Accept the competition terms before downloading.

## ULB

`Time`, `V1`–`V28`, `Amount`, and `Class` are used only in its own classifier experiment. Canonical account endpoints remain null; no graph or cross-dataset join is built.

## Synthetic ground truth

The seeded generator creates fan-in, fan-out, shared-device, multi-hop chain, coordinated community, look-alike legitimate community, and background activity scenarios. It writes transaction and account tables with `is_fraud_transaction`/`label_fraud`, `is_mule_account`, `fraud_ring_id`, `entity_role`, and `scenario_id` labels. Target labels support supervised training/evaluation but are excluded from feature builders. The manifest records the seed and artifact checksums.

## Canonical transaction fields

`transaction_id`, `source_dataset`, `event_time`, `amount`, `currency`, `tx_type`, nullable `source_account`/`dest_account`, `attributes`, nullable `label_fraud`, optional synthetic labels, and `is_simulated`.

## Local locations and commands

- Raw files: `data/raw/<dataset>/`
- Canonical files: `data/interim/<dataset>/transactions.parquet`
- Graph outputs: `data/processed/<dataset>/graph/`
- Reports: `reports/data_quality/` and `reports/evaluations/`

```powershell
uv run --active python scripts/download_data.py --dataset paysim
uv run --active python scripts/ingest_data.py --dataset paysim --sample 200000
uv run --active python scripts/ingest_data.py --dataset synthetic
```
