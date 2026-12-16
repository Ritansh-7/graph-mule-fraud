# ULB Credit Card Fraud dataset dictionary

## Source and scope

The project uses the Kaggle **Credit Card Fraud Detection** CSV supplied by the user, commonly attributed to the Machine Learning Group, ULB. The untouched source is stored locally at `data/raw/ulb/creditcard.csv` and is ignored by Git. Confirm and follow the dataset page's current terms before redistributing the file; the CSV does not contain its license terms.

Observed source shape: 284,807 rows and 31 columns; 284,315 legitimate (`Class=0`) and 492 fraud (`Class=1`) transactions. The observed fraud prevalence is 0.1727%. The source has no missing cells and 1,081 exact duplicate rows. Raw records are preserved; duplicate events are reported rather than silently removed, so benchmark results remain comparable to the supplied file.

## Columns

| Column | Type | Meaning | Use |
|---|---|---|---|
| `Time` | float | Seconds elapsed from the first transaction in this dataset; not a wall-clock timestamp | Chronological split and `event_time` |
| `V1`–`V28` | float | Anonymized PCA components; their original feature meaning is unavailable | Model input; never assign invented business semantics |
| `Amount` | float | Source transaction amount; currency metadata is not included in the CSV | Model input and transaction record |
| `Class` | integer 0/1 | Fraud target (`0` legitimate, `1` fraud) | Supervised target only; excluded from inference features |

The adapter maps `Time` to canonical `event_time`, `Amount` to `amount`, and the 28 PCA components into the canonical `attributes` map. No customer ID, card number, account identity, counterparty, or reliable transaction history is provided. Therefore customer velocity and graph features are unsupported for this dataset.

See the generated [EDA report and figures](../../reports/eda/ulb/) when running locally. Dataset SHA-256, dtypes, duplicate counts, missingness, quantiles, and chart outputs are recorded there.
