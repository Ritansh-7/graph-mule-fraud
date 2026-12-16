"""Heterogeneous GraphSAGE classifier for IEEE-CIS transaction nodes."""

from __future__ import annotations

from torch import nn
from torch.nn import functional as F
from torch_geometric.nn import HeteroConv, SAGEConv


class HeteroGraphSAGE(nn.Module):
    """Two relational mean-aggregation layers with a transaction-node head."""

    def __init__(self, metadata, hidden_channels: int = 64, out_channels: int = 2) -> None:
        super().__init__()
        node_types, edge_types = metadata
        self.node_types = node_types
        self.conv1 = HeteroConv(
            {edge: SAGEConv((-1, -1), hidden_channels) for edge in edge_types}, aggr="sum"
        )
        self.conv2 = HeteroConv(
            {
                edge: SAGEConv((hidden_channels, hidden_channels), hidden_channels)
                for edge in edge_types
            },
            aggr="sum",
        )
        self.output = nn.Linear(hidden_channels, out_channels)

    def forward(self, x_dict, edge_index_dict):
        hidden = self.conv1(x_dict, edge_index_dict)
        hidden = {node: F.relu(hidden[node]) for node in self.node_types if node in hidden}
        hidden = self.conv2(hidden, edge_index_dict)
        return self.output(hidden["transaction"])
