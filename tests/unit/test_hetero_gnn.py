import pandas as pd
import pytest

pytest.importorskip("torch")
pytest.importorskip("torch_geometric")

from scripts.train_ieee_hetero_gnn import add_holdout_transactions, build_training_graph

from fraud_platform.models.hetero_gnn import HeteroGraphSAGE


def _frame(count: int, start: int) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "transaction_id": f"tx-{i}",
                "event_time": float(start + i),
                "amount": float(10 + i),
                "tx_type": "W",
                "attributes": {"card1": f"card-{i % 4}"},
                "label_fraud": i % 2 == 1,
            }
            for i in range(count)
        ]
    )


def test_ieee_hetero_graph_only_links_holdout_to_training_attributes():
    train = _frame(20, 0)
    train_data, context = build_training_graph(train)
    holdout = _frame(2, 30)
    holdout_data, mask = add_holdout_transactions(train_data, context, holdout)
    model = HeteroGraphSAGE(train_data.metadata(), hidden_channels=8)

    train_output = model(train_data.x_dict, train_data.edge_index_dict)
    holdout_output = model(holdout_data.x_dict, holdout_data.edge_index_dict)

    assert train_output.shape == (20, 2)
    assert holdout_output.shape == (22, 2)
    assert mask.sum().item() == 2
    assert holdout_data["transaction"].y[mask].tolist() == [False, True]
