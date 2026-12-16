"""Train GraphSAGE/GAT and graph-feature XGBoost on chronological account cohorts.

Synthetic labels are authoritative only for the synthetic dataset. PaySim labels
are an account-involved-in-fraud proxy, never mule ground truth.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
from torch_geometric.data import Data
from torch_geometric.utils import add_self_loops, to_undirected
from xgboost import XGBClassifier

from fraud_platform.common.config import get_settings
from fraud_platform.graph.analytics import account_features
from fraud_platform.graph.build import build_account_graph
from fraud_platform.models.gnn import GAT, GraphSAGE

FEATURES = [
    "in_degree",
    "out_degree",
    "fan_in",
    "fan_out",
    "reciprocal_degree",
    "two_hop_reach",
    "in_amount",
    "out_amount",
    "turnover_ratio",
    "pagerank",
    "betweenness",
]


def make_snapshot(repo, cutoff: float, labels: dict[str, int]) -> tuple[pd.DataFrame, Data]:
    graph = repo.snapshot(cutoff).graph
    features = account_features(repo, cutoff)
    nodes = features.account_id.astype(str).tolist()
    node_index = {node: i for i, node in enumerate(nodes)}
    pairs = [
        (node_index[u], node_index[v])
        for u, v in graph.edges()
        if u in node_index and v in node_index
    ]
    edge_index = (
        torch.tensor(pairs, dtype=torch.long).t().contiguous()
        if pairs
        else torch.empty((2, 0), dtype=torch.long)
    )
    edge_index = add_self_loops(
        to_undirected(edge_index, num_nodes=len(nodes)), num_nodes=len(nodes)
    )[0]
    x = torch.tensor(features[FEATURES].fillna(0).to_numpy(dtype=np.float32))
    y = torch.tensor([labels.get(node, 0) for node in nodes], dtype=torch.long)
    data = Data(x=x, edge_index=edge_index, y=y)
    return features, data


def metrics(y: np.ndarray, prob: np.ndarray) -> dict[str, float]:
    if len(y) == 0 or len(np.unique(y)) < 2:
        return {"pr_auc": 0.0, "roc_auc": 0.0, "precision_at_k": 0.0, "k": int(min(10, len(y)))}
    k = min(10, len(y))
    top = np.argsort(prob)[-k:]
    return {
        "pr_auc": float(average_precision_score(y, prob)),
        "roc_auc": float(roc_auc_score(y, prob)),
        "precision_at_k": float(np.asarray(y)[top].mean()),
        "k": int(k),
    }


def train_one(
    model,
    train_data: Data,
    train_mask: torch.Tensor,
    val_data: Data,
    val_mask: torch.Tensor,
    epochs: int = 100,
) -> tuple[dict, dict[str, float]]:
    positives = int(train_data.y[train_mask].sum())
    negatives = int(train_mask.sum()) - positives
    weights = torch.tensor([1.0, max(1.0, negatives / max(positives, 1))])
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=5e-4)
    best_ap, best_state, patience = -1.0, None, 0
    for _ in range(epochs):
        model.train()
        optimizer.zero_grad()
        logits = model(train_data.x, train_data.edge_index)
        loss = torch.nn.functional.cross_entropy(
            logits[train_mask], train_data.y[train_mask], weight=weights
        )
        loss.backward()
        optimizer.step()
        model.eval()
        with torch.no_grad():
            prob = model(val_data.x, val_data.edge_index).softmax(-1)[:, 1][val_mask].cpu().numpy()
        y = val_data.y[val_mask].cpu().numpy()
        val = metrics(y, prob)
        if val["pr_auc"] > best_ap:
            best_ap = val["pr_auc"]
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
            patience = 0
        else:
            patience += 1
            if patience >= 15:
                break
    if best_state:
        model.load_state_dict(best_state)
    return model.state_dict(), {"validation_pr_auc": best_ap}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["synthetic", "paysim"], default="synthetic")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    settings = get_settings()
    data_dir = settings.data_dir / "interim" / args.dataset
    tx = pd.read_parquet(data_dir / "transactions.parquet")
    repo = build_account_graph(tx)
    if args.dataset == "synthetic":
        account_truth = pd.read_parquet(data_dir / "accounts.parquet")
        labels = dict(
            zip(
                account_truth.account_id.astype(str),
                account_truth.is_mule_account.astype(int),
                strict=True,
            )
        )
        label_note = "synthetic mule ground truth"
    else:
        labels = {}
        for row in tx[tx.label_fraud.fillna(False)].itertuples(index=False):
            labels[str(row.source_account)] = 1
            labels[str(row.dest_account)] = 1
        label_note = "PaySim account-involved-in-fraud proxy; not mule labels"
    first_seen = tx.groupby("source_account").event_time.min().to_dict()
    dest_first = tx.groupby("dest_account").event_time.min().to_dict()
    first_seen.update({k: min(first_seen.get(k, float("inf")), v) for k, v in dest_first.items()})
    first_seen_values = np.asarray(list(first_seen.values()), dtype=float)
    if len(first_seen_values) < 20:
        raise ValueError("Need at least 20 accounts for a chronological graph-learning experiment")
    # Split account cohorts by their first-seen times, then score each cohort on
    # a graph snapshot frozen at the end of that observation window.
    train_cutoff, val_cutoff = np.quantile(first_seen_values, [0.70, 0.85]).astype(float)
    test_cutoff = float(tx.event_time.max()) + 1
    train_f, train_data = make_snapshot(repo, float(train_cutoff), labels)
    val_f, val_data = make_snapshot(repo, float(val_cutoff), labels)
    test_f, test_data = make_snapshot(repo, test_cutoff, labels)
    train_mask = torch.tensor(
        [first_seen.get(n, float("inf")) < train_cutoff for n in train_f.account_id],
        dtype=torch.bool,
    )
    val_mask = torch.tensor(
        [
            (first_seen.get(n, float("inf")) >= train_cutoff)
            and (first_seen.get(n, float("inf")) < val_cutoff)
            for n in val_f.account_id
        ],
        dtype=torch.bool,
    )
    test_mask = torch.tensor(
        [first_seen.get(n, float("inf")) >= val_cutoff for n in test_f.account_id], dtype=torch.bool
    )
    if not train_mask.any() or not val_mask.any() or not test_mask.any():
        raise ValueError("A chronological account cohort is empty; adjust data or time quantiles")
    if train_data.y[train_mask].unique().numel() < 2:
        raise ValueError("Training cohort must contain both account labels")

    scaler = StandardScaler().fit(train_data.x[train_mask].numpy())
    for data in (train_data, val_data, test_data):
        data.x = torch.tensor(scaler.transform(data.x.numpy()).astype(np.float32))
    models = {
        "graphsage": GraphSAGE(train_data.num_node_features),
        "gat": GAT(train_data.num_node_features),
    }
    report = {
        "dataset": args.dataset,
        "target": label_note,
        "cohort_note": "Account cohorts are assigned by first-seen time; graph features use the cohort window's frozen cutoff snapshot.",
        "cutoffs_exclusive": {
            "train": float(train_cutoff),
            "validation": float(val_cutoff),
            "test": test_cutoff,
        },
        "cohorts": {
            "train_accounts": int(train_mask.sum()),
            "validation_accounts": int(val_mask.sum()),
            "test_accounts": int(test_mask.sum()),
            "train_positive_rate": float(train_data.y[train_mask].float().mean()),
            "validation_positive_rate": float(val_data.y[val_mask].float().mean()),
            "test_positive_rate": float(test_data.y[test_mask].float().mean()),
        },
        "feature_columns": FEATURES,
        "results": {},
    }
    artifact_dir = settings.artifact_dir / "gnn" / args.dataset
    artifact_dir.mkdir(parents=True, exist_ok=True)
    for name, model in models.items():
        state, val_metrics = train_one(
            model, train_data, train_mask, val_data, val_mask, args.epochs
        )
        model.load_state_dict(state)
        model.eval()
        with torch.no_grad():
            prob = (
                model(test_data.x, test_data.edge_index).softmax(-1)[:, 1][test_mask].cpu().numpy()
            )
        y_test = test_data.y[test_mask].cpu().numpy()
        report["results"][name] = {
            **val_metrics,
            "test": metrics(y_test, prob),
            "test_accounts": int(test_mask.sum()),
        }
        torch.save(model.state_dict(), artifact_dir / f"{name}.pt")

    # Identical chronological account cohorts for graph-feature XGBoost baseline.
    train_ids = set(train_f.account_id[train_mask.numpy()].astype(str))
    val_ids = set(val_f.account_id[val_mask.numpy()].astype(str))
    test_ids = set(test_f.account_id[test_mask.numpy()].astype(str))
    train_rows = train_f[train_f.account_id.astype(str).isin(train_ids)]
    val_rows = val_f[val_f.account_id.astype(str).isin(val_ids)]
    test_rows = test_f[test_f.account_id.astype(str).isin(test_ids)]
    xgb = XGBClassifier(
        n_estimators=150,
        max_depth=4,
        learning_rate=0.08,
        scale_pos_weight=max(
            1,
            (
                train_rows.account_id.map(labels).eq(0).sum()
                / max(train_rows.account_id.map(labels).eq(1).sum(), 1)
            ),
        ),
        eval_metric="logloss",
        random_state=args.seed,
        n_jobs=-1,
    )
    xgb.fit(train_rows[FEATURES], train_rows.account_id.map(labels).astype(int))
    val_prob = xgb.predict_proba(val_rows[FEATURES])[:, 1]
    test_prob = xgb.predict_proba(test_rows[FEATURES])[:, 1]
    report["results"]["graph_feature_xgboost"] = {
        "validation": metrics(val_rows.account_id.map(labels).to_numpy(), val_prob),
        "test": metrics(test_rows.account_id.map(labels).to_numpy(), test_prob),
        "test_accounts": len(test_rows),
    }
    import joblib

    joblib.dump(scaler, artifact_dir / "feature_scaler.joblib")
    joblib.dump(xgb, artifact_dir / "graph_feature_xgboost.joblib")
    output = settings.report_dir / "evaluations" / f"{args.dataset}_gnn_comparison.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
