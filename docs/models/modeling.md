# Modeling and observed evaluation

## Transaction models

`scripts/train_model.py --dataset paysim` uses only the canonical 200,000-row sample currently present in `data/interim/paysim/transactions.parquet`. The split is chronological at event times 11 and 12: 108,717 training rows with 120 fraud labels, 37,241 validation rows with 7 labels, and 54,042 test rows with 20 labels. The threshold is selected using validation data; test metrics use that fixed threshold.

| Model | Validation PR-AUC | Test PR-AUC | Test ROC-AUC | Test precision at top 1% |
|---|---:|---:|---:|---:|
| Logistic Regression | 0.0080 | 0.2501 | 0.9499 | 0.0148 |
| Random Forest | 0.8572 | 0.9317 | 0.9690 | 0.0352 |
| XGBoost | 0.4314 | 0.6737 | 0.9969 | 0.0352 |
| Isolation Forest (unsupervised) | 0.0007 | 0.0031 | 0.7400 | 0.0074 |

These are observed outputs in `reports/experiments/paysim/`. The validation partition has only seven positive rows, so threshold and validation metrics are highly unstable. Results on this 200k-row prefix must not be interpreted as full PaySim performance or production performance. Logistic Regression has poor PR-AUC despite high ROC-AUC, illustrating why accuracy/ROC-AUC alone are not enough for rare fraud.

Isolation Forest is trained without labels. Its validation anomaly scores are min-max scaled once and that same scale is applied to the holdout scores before validation-selected threshold evaluation. The scores are only a ranking scale, not calibrated fraud probabilities. On this run, it performed close to the 0.0004 test prevalence and substantially below supervised models.

The reproducible summary from `scripts/eda.py --dataset paysim` is saved at `reports/eda/paysim_summary.json`. It observed 147 fraud transactions among 200,000 rows (0.0735%); all 147 appear in transfer/cash-out types. Optional source-only columns such as mule and ring labels are entirely missing in PaySim, so the dataset cannot validate true mule-account or ring labels.

## ULB credit-card benchmark (user-supplied)

The supplied `creditcard.csv` was ingested in full: 284,807 rows, 492 fraud labels, no missing cells, and 1,081 exact duplicate rows. Raw records are preserved; duplicates are reported and retained to keep the benchmark intact. See [the dataset dictionary](../datasets/ulb_data_dictionary.md) and `reports/eda/ulb/` for the source hash, EDA JSON, plots, and written observations. `customer.csv` is unrelated and was not copied or used.

The chronological split uses the 70th/85th percentiles of relative `Time`: train 199,364 rows, validation 42,722, test 42,721. The test partition has 52 fraud rows (0.122% prevalence). Threshold selection used validation only. The supervised models below use the same feature set and split; Logistic Regression's `StandardScaler` is fitted only on training rows and stored inside its model pipeline.

| Model | Validation PR-AUC | Validation F1 | Test PR-AUC | Test ROC-AUC | Test precision@top 1% |
|---|---:|---:|---:|---:|---:|
| Logistic Regression | 0.8387 | 0.8350 | 0.7034 | 0.9772 | 0.0984 |
| Decision Tree | 0.6092 | 0.7573 | 0.4916 | 0.8746 | 0.0913 |
| Random Forest | 0.8571 | 0.8824 | 0.7807 | 0.9819 | 0.1007 |
| XGBoost | 0.8667 | 0.8600 | 0.7736 | 0.9811 | 0.1030 |
| Isolation Forest | 0.0342 | 0.0930 | 0.0492 | 0.9334 | 0.0656 |

XGBoost was exported as an explicit local candidate because it had the highest validation PR-AUC; the validation-selected threshold is 0.8952. At threshold 0.1 validation precision/recall were 0.821/0.821; at 0.9 they were 0.977/0.750. At the selected threshold the untouched test set yielded 39 TP, 5 FP, 13 FN, 42,664 TN (precision 0.886, recall 0.750, FPR 0.000117, FNR 0.25). Test PR-AUC is 0.7736. The held-out error list is `reports/experiments/ulb/xgboost_holdout_errors.csv`; it contains 5 false positives and 13 false negatives. These are benchmark measurements, not expected bank performance.

The training-only imbalance comparison is in `reports/experiments/ulb/imbalance_comparison.json`. For Logistic Regression, training-only SMOTE achieved validation PR-AUC 0.8566 and test PR-AUC 0.7376; random undersampling reduced test PR-AUC to 0.5620. This experiment shows SMOTE improved this validation comparison but did not exceed the selected XGBoost benchmark on holdout. No resampling was applied to validation or test rows.

## IEEE-CIS transaction and graph experiment

The local IEEE-CIS training files were ingested in full: 590,540 transactions, 20,663 fraud labels (3.499%), and 144,233 identity rows. The identity join covers 24.42% of transactions; absent identity attributes remain missing. The test split is excluded. Provenance and checksums are in data/interim/ieee-cis/manifest.json; the field dictionary and source-use notes are in docs/datasets/ieee_cis_data_dictionary.md; visual EDA is in reports/eda/ieee-cis/.

An initial comparison used the same deterministic 20,000-row sample (seed 42), sorted by TransactionDT and divided chronologically 70/15/15. XGBoost trained on 14,000 rows with train-fitted one-hot categories; GraphSAGE trained on the same 14,000-row time window, with validation/test nodes linked only to training-supported attributes. The validation-selected XGBoost threshold was 0.7297.

| Model | Validation PR-AUC | Test PR-AUC | Test ROC-AUC | Test precision at top 1% |
|---|---:|---:|---:|---:|
| XGBoost (tabular attributes) | 0.2117 | 0.1645 | 0.7534 | 0.3000 |
| Heterogeneous GraphSAGE | 0.0789 | 0.0924 | 0.6432 | 0.1000 |

At the validation-selected XGBoost threshold, the sampled test partition had 26 TP, 75 FP, 80 FN, and 2,819 TN (precision 0.257, recall 0.245). Results are exploratory: the sample is small, GNN training used 20 epochs maximum, and this comparison does not establish that graph modeling helps. The XGBoost candidate is registered but not promoted. Reproduce with scripts/train_ieee_baseline.py --max-rows 20000 --estimators 80 and scripts/train_ieee_hetero_gnn.py --max-rows 20000 --epochs 20.

Per-record false-positive and false-negative details are in reports/experiments/ieee-cis/xgboost_holdout_errors.csv; the file excludes raw card, device, and email attributes.

## Graph models

`scripts/train_gnn.py --dataset synthetic --epochs 50` was run using an account-first-seen chronological cohort split and frozen graph snapshots. The latest report is `reports/evaluations/synthetic_gnn_comparison.json`.

| Model | Test PR-AUC | Test ROC-AUC | Precision@10 |
|---|---:|---:|---:|
| GraphSAGE | 0.7492 | 0.7712 | 0.90 |
| GAT | 0.3981 | 0.4125 | 0.30 |
| Graph-feature XGBoost | 0.6928 | 0.5541 | 1.00 |

The synthetic test cohort contains only 84 accounts and has a 45.2% mule rate, compared with 5.4% in training. These measures are useful for confirming the pipeline and temporal cohort mechanics; they are not representative of real bank data. Repeat seeds and use larger independently sourced data before comparing architectures.

PaySim account evaluation is separately reported in `reports/evaluations/paysim_account_proxy_metrics.json`. Its target is future account involvement in a fraud-labeled transaction, not mule status. The current fan-in/fan-out heuristic is weak and should not be presented as a validated PaySim mule detector.

## Calibration and model lifecycle

The default hybrid fusion is weighted, not statistically calibrated. To fit the optional isotonic mapping, provide a held-out **validation-only** Parquet with transaction probability, account/community signals, and `label_fraud` to `scripts/calibrate_hybrid.py`. The API loads the resulting local artifact if present. Never fit calibration or choose thresholds on the test set.

Training saves a local model artifact, logs metrics and that artifact to MLflow when installed, and registers a candidate under `artifacts/registry/`. Promotion is an explicit CLI operation after validation review; it is not automatic. The local registry supports a validation PR-AUC gate and one-step rollback.
