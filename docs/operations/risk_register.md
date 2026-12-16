# Risk Register

| Risk | Impact | Mitigation and current state |
|---|---|---|
| IEEE-CIS/ULB files unavailable | Their ingestion/training cannot be evidenced | Adapters, checks, and separate experiment paths exist; IEEE-CIS terms and ULB download are external prerequisites |
| Extreme class imbalance | ROC-AUC/accuracy can look good while fraud capture is poor | PR-AUC and Precision@K are reported; current PaySim validation has only seven positive examples |
| PaySim account target is a proxy | Mule claims would be unsupported | Future fraud-involved accounts are explicitly named proxy labels; no true mule labels exist in PaySim |
| Synthetic-to-real gap | Synthetic metrics may overstate real-world ability | Synthetic results are labeled; graph ring recovery and heuristic mule scores are currently weak |
| Graph temporal leakage | Invalid model evaluation | Strict `< cutoff` snapshots, equal-time batching, explicit cutoff columns, and unit tests |
| Large graphs exceed local memory | Build/training may fail on full 6.36M PaySim | Current run uses a 200k-row sample; larger work needs streaming aggregation/sampling and memory measurement |
| API accepts upstream probabilities | Caller can submit arbitrary risk signals | Documentation identifies it as a scoring boundary, not a self-contained model server; no authentication is configured |
| MLflow model serialization security | Untrusted package loading can execute or destabilize a process | Local joblib artifacts are logged as files; MLflow model packaging is not used to bypass skops trust checks |
| Docker not verified | Compose may have configuration/runtime issues | Dockerfile/Compose and CI are written; the Docker stack was not run locally |
| AWS costs and security | Accidental bill or exposed services | Terraform defaults to zero resources; no `apply` or AWS resource creation performed; private networking/security still needed |
| Windows process/thread limits | Test runners may fail to spawn worker threads | Tests passed with BLAS thread counts limited to one; native venv launcher was unreliable in the authoring session |

## Stop conditions

- Do not train or report on real financial customer data.
- Do not treat a synthetic hold as a real payment block.
- Do not promote a model from its test score; promotion gates must use validation evidence.
- Do not apply Terraform until a resource-by-resource cost and security review is approved.
