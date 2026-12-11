# Dataset Strategy

Four datasets, four roles. **Never merged into one training set.** Each has a
dataset-specific adapter into the canonical transaction schema.

## A. PaySim — primary account-transfer graph

- Source: <https://www.kaggle.com/datasets/ealaxi/paysim1>
- ~6.36M transactions, ~8,213 fraud (`isFraud`), 11 columns.
- Columns: `step, type, amount, nameOrig, oldbalanceOrg, newbalanceOrig,
  nameDest, oldbalanceDest, newbalanceDest, isFraud, isFlaggedFraud`.

Rules:

- `nameOrig` / `nameDest` → graph endpoints only, **never** tabular features.
- `isFlaggedFraud` → excluded from predictors (existing rule-based flag = leakage).
- `isFraud` → transaction label only. An account "involved in fraud" label is a
  documented **proxy**, not a mule label.
- `step` → time axis for chronological splits and graph cutoffs.
- Before assigning node types, verify whether `nameDest` values starting with
  `M` are merchants (PaySim convention) — inspect data, don't assume.

Used for: transaction classification, account-transfer graph, fan-in/out,
multi-hop, GraphSAGE/GAT account experiments (proxy labels), mule-risk proxies.

## B. IEEE-CIS Fraud Detection — heterogeneous graph

- Source: <https://www.kaggle.com/competitions/ieee-fraud-detection/data>
- `train_transaction.csv` (~590k), `train_identity.csv` (~144k), joined on
  `TransactionID` (left join; many transactions have no identity row).

Rules:

- Build heterogeneous graph: Transaction nodes ↔ attribute nodes for card
  (`card1–6`, `card4–6` are hashed categorical), device (`DeviceType`,
  `DeviceInfo`), address (`addr1`, `addr2`, P/email fields), email domain.
- Entity keys are **field-namespaced**: `card1=X` and `DeviceInfo=X` are
  different nodes even if the string matches.
- Apply cardinality thresholds: attributes shared by very few or almost all
  transactions carry little signal; drop or bucket extremes.
- Attributes are **relationship signals, not verified identities**.
- No invented account-to-account money flows.
- Kaggle competition rules apply; `isFraud` is the label.

Used for: heterogeneous GNN transaction classification.

## C. ULB Credit Card Fraud — independent tabular benchmark

- Source: <https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud>
- 284,807 rows, `Time, V1–V28, Amount, Class`; ~0.17% fraud.

Rules:

- Tabular benchmark only. PCA features → no identities.
- **No graph construction. No merging with other datasets.**
- Results reported independently.

## D. Synthetic fraud-ring generator — ground truth

Generated deterministically (seeded) into `data/synthetic/`:

- Entity roles: legitimate customer, fraud initiator, mule, intermediate,
  destination, merchant.
- Scenarios: fan-in to common account, fan-out distribution, shared device,
  multi-hop chains, cycles, coordinated communities, look-alike legitimate
  communities, background noise.
- Ground-truth fields (never features): `is_fraud_transaction`,
  `is_mule_account`, `fraud_ring_id`, `entity_role`, `scenario_id`.

Used for: real ring-recovery metrics, mule classification, community evaluation.
All results labelled **synthetic**.

## Canonical transaction schema (adapter output)

| field | type | notes |
|---|---|---|
| `transaction_id` | str | deterministic: `{dataset}:{source_id}` |
| `source_dataset` | str | paysim / ieee_cis / ulb / synthetic |
| `event_time` | int/float | step or unix-ish time; dataset-specific scale documented |
| `amount` | float | |
| `currency` | str | constant per dataset |
| `tx_type` | str | dataset-specific, mapped |
| `source_account` | str\|null | namespaced `acct:{id}` |
| `dest_account` | str\|null | namespaced `acct:{id}` or `merchant:{id}` |
| `attributes` | dict/JSON | dataset-specific extra fields, namespaced |
| `label_fraud` | bool\|null | transaction fraud label |
| `label_mule` | bool\|null | synthetic only |
| `fraud_ring_id` | str\|null | synthetic only |
| `entity_role` | str\|null | synthetic only |
| `scenario_id` | str\|null | synthetic only |
| `is_simulated` | bool | true for replayed/synthetic events |

Ground-truth columns are excluded from feature matrices by construction
(feature builder takes an explicit allowlist).

## Kaggle access

- Requires `kaggle.json` API token at `C:\Users\ritan\.kaggle\kaggle.json`
  (Kaggle → Settings → API → Create New Token). Never commit it.
- IEEE-CIS requires accepting competition rules on kaggle.com while logged in;
  the API download fails otherwise.
- `scripts/download_data.py` downloads to `data/raw/<dataset>/` and writes a
  manifest entry (filename, bytes, sha256, retrieved_at).
