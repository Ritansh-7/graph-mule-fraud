"""Dataset-specific graph builders. Labels are retained on edges, never node features."""

from __future__ import annotations

from collections import Counter
from typing import Any

import networkx as nx
import pandas as pd

from fraud_platform.graph.repository import NetworkXGraphRepository


def _value(value: Any) -> Any:
    return value.item() if hasattr(value, "item") else value


def build_account_graph(transactions: pd.DataFrame) -> NetworkXGraphRepository:
    """Build an account transfer MultiDiGraph from canonical PaySim/synthetic rows."""
    graph = nx.MultiDiGraph()
    first_seen: dict[str, float] = {}
    last_seen: dict[str, float] = {}
    for row in transactions.itertuples(index=False):
        src, dst = getattr(row, "source_account", None), getattr(row, "dest_account", None)
        if pd.isna(src) or pd.isna(dst):
            continue
        src, dst = str(src), str(dst)
        time = float(row.event_time)
        for node in (src, dst):
            first_seen[node] = min(first_seen.get(node, time), time)
            last_seen[node] = max(last_seen.get(node, time), time)
            graph.add_node(
                node, node_type="merchant" if node.startswith("merchant:") else "account"
            )
        attrs = {
            "edge_id": str(row.transaction_id),
            "edge_type": "TRANSFER",
            "event_time": time,
            "amount": float(row.amount),
            "tx_type": str(row.tx_type),
            "label_fraud": None if pd.isna(row.label_fraud) else bool(row.label_fraud),
        }
        graph.add_edge(src, dst, key=attrs["edge_id"], **attrs)
    nx.set_node_attributes(graph, first_seen, "first_seen")
    nx.set_node_attributes(graph, last_seen, "last_seen")
    return NetworkXGraphRepository(graph)


def build_transaction_heterograph(transactions: pd.DataFrame) -> nx.MultiDiGraph:
    """Build account→transaction→account relations without collapsing events."""
    graph = nx.MultiDiGraph()
    for row in transactions.itertuples(index=False):
        src, dst = getattr(row, "source_account", None), getattr(row, "dest_account", None)
        if pd.isna(src) or pd.isna(dst):
            continue
        src, dst = str(src), str(dst)
        event_time = float(row.event_time)
        amount = float(row.amount)
        tx_node = f"transaction:{row.transaction_id}"
        graph.add_node(tx_node, node_type="transaction", event_time=event_time)
        graph.add_node(src, node_type="merchant" if src.startswith("merchant:") else "account")
        graph.add_node(dst, node_type="merchant" if dst.startswith("merchant:") else "account")
        edge_attrs = {"event_time": event_time, "amount": amount, "tx_type": str(row.tx_type)}
        graph.add_edge(
            src, tx_node, key=f"{row.transaction_id}:initiated", edge_type="INITIATED", **edge_attrs
        )
        graph.add_edge(
            tx_node,
            dst,
            key=f"{row.transaction_id}:received",
            edge_type="RECEIVED_BY",
            **edge_attrs,
        )
    return graph


def build_ieee_heterograph(
    transactions: pd.DataFrame,
    *,
    min_support: int = 5,
    max_fraction: float = 0.5,
    fields: set[str] | None = None,
) -> nx.MultiDiGraph:
    """Build transaction-to-shared-attribute graph without fabricating accounts."""
    if min_support < 1 or not 0 < max_fraction <= 1:
        raise ValueError("min_support must be >=1 and max_fraction in (0, 1]")
    parsed: list[dict[str, Any]] = []
    support: Counter[tuple[str, str]] = Counter()
    for row in transactions.itertuples(index=False):
        attrs = row.attributes if isinstance(row.attributes, dict) else {}
        filtered = {
            str(field): str(_value(value))
            for field, value in attrs.items()
            if not pd.isna(value) and (fields is None or field in fields)
        }
        parsed.append(filtered)
        support.update((field, value) for field, value in filtered.items())
    graph = nx.MultiDiGraph()
    denominator = max(len(transactions), 1)
    for row, attrs in zip(transactions.itertuples(index=False), parsed, strict=True):
        tx_node = f"transaction:{row.transaction_id}"
        graph.add_node(tx_node, node_type="transaction", event_time=float(row.event_time))
        for field, value in attrs.items():
            count = support[(field, value)]
            if count < min_support or count / denominator > max_fraction:
                continue
            attr_node = f"{field}:{value}"
            graph.add_node(attr_node, node_type=f"{field}_attr", field=field)
            graph.add_edge(tx_node, attr_node, edge_type=f"HAS_{field.upper()}")
    return graph
