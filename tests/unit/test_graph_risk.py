import pandas as pd

from fraud_platform.features.transaction_features import get_feature_columns
from fraud_platform.graph.analytics import account_features, transaction_graph_features
from fraud_platform.graph.build import (
    build_account_graph,
    build_ieee_heterograph,
    build_transaction_heterograph,
)
from fraud_platform.risk.hybrid import HybridRiskEngine


def _transactions() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "transaction_id": "t1",
                "event_time": 1.0,
                "amount": 10.0,
                "source_account": "a",
                "dest_account": "b",
                "tx_type": "TRANSFER",
                "label_fraud": False,
            },
            {
                "transaction_id": "t2",
                "event_time": 2.0,
                "amount": 15.0,
                "source_account": "a",
                "dest_account": "c",
                "tx_type": "TRANSFER",
                "label_fraud": True,
            },
            {
                "transaction_id": "t3",
                "event_time": 2.0,
                "amount": 12.0,
                "source_account": "a",
                "dest_account": "d",
                "tx_type": "TRANSFER",
                "label_fraud": False,
            },
        ]
    )


def test_snapshot_excludes_cutoff_and_future_edges():
    repo = build_account_graph(_transactions())
    snapshot = repo.snapshot(2.0)
    assert snapshot.graph.number_of_edges() == 1
    assert set(snapshot.graph.edges()) == {("a", "b")}
    assert "c" not in snapshot.graph


def test_transaction_graph_features_batch_equal_timestamps():
    features = transaction_graph_features(_transactions()).set_index("transaction_id")
    assert features.loc["t2", "src_prior_out_degree"] == 1
    assert features.loc["t3", "src_prior_out_degree"] == 1


def test_graph_account_features_have_cutoff_and_no_labels():
    features = account_features(build_account_graph(_transactions()), 2.0)
    assert set(features.cutoff) == {2.0}
    assert "label_fraud" not in features.columns
    assert features.set_index("account_id").loc["a", "out_degree"] == 1


def test_ieee_heterograph_namespaces_attributes_and_applies_support():
    tx = pd.DataFrame(
        [
            {
                "transaction_id": f"t{i}",
                "event_time": float(i),
                "attributes": {"card1": "same", "DeviceInfo": "phone"},
            }
            for i in range(3)
        ]
    )
    graph = build_ieee_heterograph(tx, min_support=2, max_fraction=1.0)
    assert graph.number_of_nodes() == 5
    assert "card1:same" in graph
    assert "DeviceInfo:same" not in graph


def test_transaction_heterograph_preserves_account_transaction_relations():
    graph = build_transaction_heterograph(_transactions().iloc[:1])
    assert graph.number_of_nodes() == 3
    assert graph.number_of_edges() == 2
    assert graph.has_edge("a", "transaction:t1")
    assert graph["a"]["transaction:t1"]["t1:initiated"]["edge_type"] == "INITIATED"
    assert graph["transaction:t1"]["b"]["t1:received"]["edge_type"] == "RECEIVED_BY"


def test_hybrid_risk_decisions_and_validation():
    engine = HybridRiskEngine(0.5, 0.8, graph_weight=0.5)
    assert engine.score(0.1).decision == "ALLOW"
    assert engine.score(0.9, destination_account_risk=0.9).decision == "SIMULATED_HOLD"
    assert engine.score(1.0, community_risk=0.9, simulated=False).decision == "REVIEW"


def test_synthetic_target_columns_are_not_features():
    frame = pd.DataFrame(
        {
            "amount": [1.0],
            "is_fraud_transaction": [True],
            "label_fraud": [True],
            "is_mule_account": [True],
            "fraud_ring_id": ["ring-1"],
        }
    )
    assert get_feature_columns(frame) == ["amount"]
