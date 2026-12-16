# Project walkthrough and interview notes

## Resume-ready summary

Built a reproducible fraud-monitoring demo using a chronological evaluation design, a class-imbalanced ULB card benchmark, sklearn/XGBoost baselines, MLflow tracking, checksum-verified model bundles, FastAPI inference, SQL persistence, idempotent alerts, and Streamlit/Prometheus monitoring. Added a graph fraud/mule research track on PaySim and controlled synthetic data, clearly separating proxy/synthetic labels from ULB card fraud.

## Measured achievements

- Ingested and validated all 284,807 supplied transactions; documented 492 fraud rows, no missing cells, and 1,081 exact duplicates.
- Used a 70/15/15 chronological split; trained Logistic Regression, Decision Tree, Random Forest, XGBoost, and Isolation Forest.
- Selected XGBoost using validation PR-AUC (0.8667), then measured holdout PR-AUC 0.7736 at 42,721 test rows. At its validation-picked threshold, the holdout had 39 true positives, 5 false positives, and 13 false negatives.
- Compared class weighting, random under/oversampling, and train-only SMOTE. SMOTE improved logistic validation PR-AUC but did not exceed the chosen XGBoost holdout score.
- Verified `/predict` and `/predict/batch` with the exported model and temporary database; verified model version, request ID, alert persistence, audit rows, and metrics endpoint.

These are benchmark results, not production impact or bank performance claims.

## Architecture explanation

Raw CSV -> schema validation -> canonical transaction table -> chronological feature engineering -> model comparison/validation threshold -> immutable bundle -> FastAPI scoring -> SQL transaction/score/alert/audit -> Streamlit investigation and Prometheus/Grafana telemetry.

The ULB benchmark has no identity graph; graph features and mule labels are evaluated only on PaySim proxies or synthetic ground truth. Static CSV replay is simulated event traffic.

## Interview questions to prepare

1. Why is PR-AUC more informative than accuracy for 0.17% fraud prevalence?
2. Why split by relative transaction time, and what does that still fail to simulate?
3. How do validation thresholds trade false positives against false negatives?
4. Why must SMOTE be applied only inside the training fold?
5. What does the model checksum protect, and what risks remain with joblib artifacts?
6. How does event ID idempotency prevent repeated alerts?
7. Why are duplicate benchmark rows retained and documented here?
8. Why can’t this dataset support customer velocity or graph features?
9. How would delayed labels support monitoring without leaking into model selection?
10. What additional security, latency, availability, and governance controls are needed before a bank deployment?
