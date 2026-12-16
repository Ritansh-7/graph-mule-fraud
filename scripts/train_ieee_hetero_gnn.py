"""Train a leakage-aware heterogeneous GNN on canonical IEEE-CIS transactions.

Only attributes observed in the training period become graph nodes. Validation
and test transactions read from those historical attribute nodes; they do not
contribute messages back into the graph.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
from torch_geometric.data import HeteroData

from fraud_platform.common.config import get_settings
from fraud_platform.graph.build import build_ieee_heterograph
from fraud_platform.models.hetero_gnn import HeteroGraphSAGE

CATEGORICAL_FIELDS = {
    "card1",
    "card2",
    "card3",
    "card4",
    "card5",
    "card6",
    "addr1",
    "addr2",
    "P_emaildomain",
    "R_emaildomain",
    "DeviceType",
    "DeviceInfo",
}


def _row_features(frame: pd.DataFrame) -> np.ndarray:
    amount = pd.to_numeric(frame.amount, errors="coerce").fillna(0).clip(lower=0)
    time = pd.to_numeric(frame.event_time, errors="coerce").fillna(0)
    return np.column_stack((np.log1p(amount.to_numpy()), time.to_numpy())).astype(np.float32)


def _attrs(row) -> dict[str, str]:
    attrs = row.attributes if isinstance(row.attributes, dict) else {}
    result = {
        str(k): str(v) for k, v in attrs.items() if k in CATEGORICAL_FIELDS and not pd.isna(v)
    }
    if not pd.isna(row.tx_type):
        result["ProductCD"] = str(row.tx_type)
    return result


def build_training_graph(frame: pd.DataFrame, scaler: StandardScaler | None = None):
    graph = build_ieee_heterograph(
        frame,
        min_support=5,
        max_fraction=0.25,
        fields=CATEGORICAL_FIELDS,
    )
    tx_rows = list(frame.itertuples(index=False))
    tx_ids = [f"transaction:{row.transaction_id}" for row in tx_rows]
    tx_index = {node: i for i, node in enumerate(tx_ids)}
    attr_nodes = sorted(
        node for node, data in graph.nodes(data=True) if data["node_type"] != "transaction"
    )
    node_types = sorted({graph.nodes[node]["node_type"] for node in attr_nodes})
    data = HeteroData()
    numeric = _row_features(frame)
    if scaler is None:
        scaler = StandardScaler().fit(numeric)
    data["transaction"].x = torch.tensor(scaler.transform(numeric), dtype=torch.float32)
    data["transaction"].y = torch.tensor(frame.label_fraud.fillna(False).astype(int).to_numpy())
    for node_type in node_types:
        nodes = [node for node in attr_nodes if graph.nodes[node]["node_type"] == node_type]
        data[node_type].x = torch.ones((len(nodes), 1), dtype=torch.float32)
    attr_indexes = {
        node_type: {
            node: index
            for index, node in enumerate(
                node for node in attr_nodes if graph.nodes[node]["node_type"] == node_type
            )
        }
        for node_type in node_types
    }
    edge_pairs: dict[tuple[str, str, str], list[tuple[int, int]]] = {}
    for source, target, attrs in graph.edges(data=True):
        relation = (
            "transaction",
            "has_" + attrs["edge_type"][4:].lower(),
            graph.nodes[target]["node_type"],
        )
        tx_pos = tx_index[source]
        attr_pos = attr_indexes[relation[2]][target]
        edge_pairs.setdefault(relation, []).append((tx_pos, attr_pos))
        reverse = (relation[2], "to_transaction", "transaction")
        edge_pairs.setdefault(reverse, []).append((attr_pos, tx_pos))
    edge_index_types = set(edge_pairs)
    for node_type in node_types:
        edge_index_types.add((node_type, "to_transaction", "transaction"))
    edge_index_types.add(("transaction", "self", "transaction"))
    for edge_type in sorted(edge_index_types):
        pairs = edge_pairs.get(edge_type, [])
        if edge_type == ("transaction", "self", "transaction"):
            pairs = [(index, index) for index in range(len(tx_rows))]
        data[edge_type].edge_index = (
            torch.tensor(pairs, dtype=torch.long).t().contiguous()
            if pairs
            else torch.empty((2, 0), dtype=torch.long)
        )
    context = {
        "attr_indexes": attr_indexes,
        "attr_node_types": {node: graph.nodes[node]["node_type"] for node in attr_nodes},
        "tx_count": len(tx_rows),
        "edge_types": edge_index_types,
        "scaler": scaler,
    }
    return data, context


def add_holdout_transactions(
    data: HeteroData, context: dict, frame: pd.DataFrame
) -> tuple[HeteroData, torch.Tensor]:
    """Append holdout nodes with read-only links to attributes seen in training."""
    output = data.clone()
    start = context["tx_count"]
    features = context["scaler"].transform(_row_features(frame))
    output["transaction"].x = torch.cat(
        (output["transaction"].x, torch.tensor(features, dtype=torch.float32)), dim=0
    )
    labels = torch.tensor(frame.label_fraud.fillna(False).astype(int).to_numpy())
    output["transaction"].y = torch.cat((output["transaction"].y, labels))
    self_type = ("transaction", "self", "transaction")
    self_edges = torch.arange(start, start + len(frame), dtype=torch.long).repeat(2, 1)
    output[self_type].edge_index = torch.cat((output[self_type].edge_index, self_edges), dim=1)
    reverse_edges: dict[tuple[str, str, str], list[tuple[int, int]]] = {}
    for offset, row in enumerate(frame.itertuples(index=False)):
        for field, value in _attrs(row).items():
            node_type = field + "_attr"
            attr_id = f"{field}:{value}"
            attr_pos = context["attr_indexes"].get(node_type, {}).get(attr_id)
            if attr_pos is not None:
                reverse_edges.setdefault((node_type, "to_transaction", "transaction"), []).append(
                    (attr_pos, start + offset)
                )
    for edge_type, pairs in reverse_edges.items():
        extra = torch.tensor(pairs, dtype=torch.long).t().contiguous()
        output[edge_type].edge_index = torch.cat((output[edge_type].edge_index, extra), dim=1)
    mask = torch.zeros(len(output["transaction"].y), dtype=torch.bool)
    mask[start:] = True
    return output, mask


def score_metrics(y: np.ndarray, scores: np.ndarray) -> dict[str, float | int]:
    k = min(100, len(y))
    top = np.argsort(scores)[-k:] if k else np.array([], dtype=int)
    return {
        "pr_auc": float(average_precision_score(y, scores)) if len(np.unique(y)) > 1 else 0.0,
        "roc_auc": float(roc_auc_score(y, scores)) if len(np.unique(y)) > 1 else 0.0,
        "precision_at_100": float(y[top].mean()) if k else 0.0,
        "k": int(k),
        "rows": int(len(y)),
        "positive_rate": float(y.mean()) if len(y) else 0.0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--epochs", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--max-rows",
        type=int,
        default=50_000,
        help="Deterministic graph-experiment sample; use 0 to include all labeled rows",
    )
    args = parser.parse_args()
    if args.max_rows < 0:
        parser.error("--max-rows must be nonnegative")
    torch.manual_seed(args.seed)
    settings = get_settings()
    path = settings.data_dir / "interim" / "ieee-cis" / "transactions.parquet"
    if not path.exists():
        raise FileNotFoundError("IEEE-CIS data unavailable; run scripts/ingest_data.py first")
    frame = pd.read_parquet(path).dropna(subset=["label_fraud"]).sort_values("event_time")
    if frame.label_fraud.nunique() < 2:
        raise ValueError("IEEE-CIS labeled training data must contain both classes")
    source_rows = len(frame)
    if args.max_rows and len(frame) > args.max_rows:
        frame = frame.sample(n=args.max_rows, random_state=args.seed).sort_values(
            ["event_time", "transaction_id"]
        )
        frame = frame.reset_index(drop=True)
    train_end, val_end = frame.event_time.quantile([0.70, 0.85]).to_numpy(dtype=float)
    train = frame[frame.event_time < train_end].reset_index(drop=True)
    validation = frame[(frame.event_time >= train_end) & (frame.event_time < val_end)].reset_index(
        drop=True
    )
    test = frame[frame.event_time >= val_end].reset_index(drop=True)
    if min(len(train), len(validation), len(test)) == 0:
        raise ValueError("Chronological IEEE-CIS split produced an empty partition")

    train_data, context = build_training_graph(train)
    val_data, val_mask = add_holdout_transactions(train_data, context, validation)
    test_data, test_mask = add_holdout_transactions(train_data, context, test)
    model = HeteroGraphSAGE(train_data.metadata(), hidden_channels=32)
    positive = int(train_data["transaction"].y.sum())
    negative = len(train_data["transaction"].y) - positive
    weights = torch.tensor([1.0, max(1.0, negative / max(positive, 1))])
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01, weight_decay=5e-4)
    best_ap, best_state, patience = -1.0, None, 0
    train_count = context["tx_count"]
    for _ in range(args.epochs):
        model.train()
        optimizer.zero_grad()
        logits = model(train_data.x_dict, train_data.edge_index_dict)
        loss = torch.nn.functional.cross_entropy(
            logits[:train_count], train_data["transaction"].y, weight=weights
        )
        loss.backward()
        optimizer.step()
        model.eval()
        with torch.no_grad():
            val_prob = (
                model(val_data.x_dict, val_data.edge_index_dict).softmax(-1)[val_mask, 1].numpy()
            )
        val_y = val_data["transaction"].y[val_mask].numpy()
        val_ap = average_precision_score(val_y, val_prob)
        if val_ap > best_ap:
            best_ap = val_ap
            best_state = {key: value.detach().clone() for key, value in model.state_dict().items()}
            patience = 0
        else:
            patience += 1
            if patience >= 10:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    model.eval()
    with torch.no_grad():
        test_prob = (
            model(test_data.x_dict, test_data.edge_index_dict).softmax(-1)[test_mask, 1].numpy()
        )
    test_y = test_data["transaction"].y[test_mask].numpy()
    report = {
        "dataset": "ieee-cis",
        "source_rows": source_rows,
        "experiment_rows": len(frame),
        "sample_seed": args.seed,
        "max_rows": args.max_rows,
        "target": "IEEE-CIS transaction fraud label",
        "split": "chronological 70/15/15; holdout nodes link only to attributes supported in training",
        "cutoffs": {
            "train_end_exclusive": float(train_end),
            "validation_end_exclusive": float(val_end),
        },
        "train_rows": len(train),
        "validation": score_metrics(val_y, val_prob),
        "test": score_metrics(test_y, test_prob),
        "epochs_requested": args.epochs,
        "best_validation_pr_auc": float(best_ap),
    }
    output_dir = settings.artifact_dir / "gnn" / "ieee-cis"
    output_dir.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), output_dir / "hetero_graphsage.pt")
    import joblib

    joblib.dump(context["scaler"], output_dir / "feature_scaler.joblib")
    (output_dir / "attribute_vocabulary.json").write_text(
        json.dumps(context["attr_indexes"], indent=2), encoding="utf-8"
    )
    report_path = settings.report_dir / "evaluations" / "ieee_cis_hetero_gnn.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
