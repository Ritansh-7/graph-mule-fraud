# IEEE-CIS Fraud Detection data dictionary

## Source and permitted use

Source: [Kaggle IEEE-CIS Fraud Detection competition](https://www.kaggle.com/c/ieee-fraud-detection). Kaggle marks the data as subject to the competition rules. Those rules describe non-commercial use and require reasonable measures to prevent access by people who have not agreed to the rules. Keep the raw files and derived row-level data private; do not publish or redistribute them. See the [competition rules](https://www.kaggle.com/c/ieee-fraud-detection/rules).

This project uses only `train_transaction.csv` and `train_identity.csv`. They are joined by `TransactionID`; transactions without identity rows are retained. The unlabeled `test_*.csv` files are excluded from fitting and evaluation.

## Source fields used by this project

| Field | Source | Meaning and treatment |
|---|---|---|
| `TransactionID` | transaction and identity | Competition transaction key; namespaced as `ieee_cis:<id>`. Used only to join source tables and identify events. |
| `isFraud` | transaction | Binary target (0/1) in the labeled training file. Never used as a feature. |
| `TransactionDT` | transaction | Time delta in seconds from an unspecified reference datetime, not a real calendar timestamp. Used for ordering and chronological splits. |
| `TransactionAmt` | transaction | Transaction amount in USD. Mapped to canonical `amount`. |
| `ProductCD` | transaction | Product/service category code. Mapped to canonical `tx_type` and used as an interaction attribute. |
| `card1`–`card6` | transaction | Anonymized card-related categorical attributes. Preserved as namespaced values; not interpreted as verified cardholder identity. |
| `addr1`, `addr2` | transaction | Anonymized address-related categorical attributes. Preserved as relationship signals, not verified locations. |
| `P_emaildomain`, `R_emaildomain` | transaction | Purchaser and recipient email-domain attributes. Preserved as relationship signals, not verified email identities. |
| `DeviceType`, `DeviceInfo` | identity | Device attributes joined by transaction key. Missing identity rows remain missing. They are not proof of a unique physical device. |

Other columns in the original files are not included in this first graph experiment. The raw files are unchanged. The selected columns are recorded in `data/interim/ieee-cis/manifest.json`.

## Current local profile

The ingested training file contains 590,540 rows, 20,663 fraud labels (3.499%), and no rejected transaction rows. The identity file contains 144,233 rows and matches 24.42% of training transactions. The identity match rate is not an error: the source states that not every transaction has identity information.

This dataset describes e-commerce transaction and transaction-attribute relationships. It does not provide verified bank-account transfer endpoints or authoritative mule/ring labels. Use it for transaction fraud classification and a heterogeneous transaction-attribute graph; use PaySim for account-transfer graphs and controlled synthetic data for known ring/mule recovery experiments.
