"""Leakage-aware account, community, and transaction graph features."""

from __future__ import annotations

from collections import defaultdict

import networkx as nx
import numpy as np
import pandas as pd

from fraud_platform.graph.repository import NetworkXGraphRepository


def account_features(repository: NetworkXGraphRepository, cutoff: float) -> pd.DataFrame:
    """Compute account activity using edges strictly earlier than cutoff."""
    graph = repository.snapshot(cutoff).graph
    rows = []
    for node in sorted(graph.nodes):
        incoming = list(graph.in_edges(node, keys=True, data=True))
        outgoing = list(graph.out_edges(node, keys=True, data=True))
        predecessors = set(graph.predecessors(node))
        successors = set(graph.successors(node))
        two_hop = set()
        for neighbor in successors:
            two_hop.update(graph.successors(neighbor))
        two_hop.discard(node)
        two_hop.difference_update(successors)
        in_amount = sum(float(e[3].get("amount", 0)) for e in incoming)
        out_amount = sum(float(e[3].get("amount", 0)) for e in outgoing)
        rows.append(
            {
                "account_id": node,
                "cutoff": cutoff,
                "in_degree": len(incoming),
                "out_degree": len(outgoing),
                "fan_in": len({e[0] for e in incoming}),
                "fan_out": len({e[1] for e in outgoing}),
                "reciprocal_degree": len(predecessors & successors),
                "two_hop_reach": len(two_hop),
                "in_amount": in_amount,
                "out_amount": out_amount,
                "turnover_ratio": out_amount / in_amount if in_amount > 0 else 0.0,
                "pagerank": 0.0,
                "betweenness": 0.0,
            }
        )
    if not rows:
        return pd.DataFrame(
            columns=[
                "account_id",
                "cutoff",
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
        )
    simple = nx.DiGraph()
    simple.add_nodes_from(graph.nodes)
    simple.add_edges_from((src, dst) for src, dst in graph.edges())
    pr = nx.pagerank(simple, alpha=0.85) if simple.number_of_edges() else {n: 0.0 for n in simple}
    bc = (
        nx.betweenness_centrality(simple, normalized=True)
        if simple.number_of_edges() and len(simple) < 5_000
        else {n: 0.0 for n in simple}
    )
    for row in rows:
        row["pagerank"] = float(pr.get(row["account_id"], 0.0))
        row["betweenness"] = float(bc.get(row["account_id"], 0.0))
    return pd.DataFrame(rows)


def community_assignments(repository: NetworkXGraphRepository, cutoff: float) -> pd.DataFrame:
    """Return deterministic connected-community IDs on the undirected snapshot."""
    graph = repository.snapshot(cutoff).graph.to_undirected()
    if graph.number_of_edges() and hasattr(nx.community, "louvain_communities"):
        groups = nx.community.louvain_communities(graph, seed=42, weight=None)
    else:
        groups = nx.connected_components(graph)
    components = sorted((sorted(c) for c in groups), key=lambda c: (c[0], len(c)))
    return pd.DataFrame(
        [
            {"account_id": node, "community_id": f"community-{i:06d}", "cutoff": cutoff}
            for i, nodes in enumerate(components)
            for node in nodes
        ],
        columns=["account_id", "community_id", "cutoff"],
    )


def community_risk(features: pd.DataFrame) -> pd.DataFrame:
    """Score components from suspicious topology and concentration, not labels.

    Signals are continuous and scaled by the strongest community, so risk is
    spread across communities instead of collapsing to one fixed value.
    """
    columns = ["community_id", "size", "risk_score", "reason_codes"]
    if features.empty:
        return pd.DataFrame(columns=columns)
    data = features.copy()
    in_amount = pd.to_numeric(data.get("in_amount", 0), errors="coerce").fillna(0.0)
    out_amount = pd.to_numeric(data.get("out_amount", 0), errors="coerce").fillna(0.0)
    data["degree"] = data["in_degree"] + data["out_degree"]
    data["balanced"] = (
        (in_amount > 0)
        & (out_amount > 0)
        & data["turnover_ratio"].between(0.75, 1.25)
    )
    grouped = data.groupby("community_id", sort=True)
    summary = grouped.agg(
        size=("account_id", "size"),
        fan_in=("fan_in", "max"),
        fan_out=("fan_out", "max"),
        pagerank=("pagerank", "max"),
        degree=("degree", "max"),
        balanced_share=("balanced", "mean"),
    ).reset_index()

    def saturate(values: pd.Series, scale: float) -> pd.Series:
        clipped = np.clip(values.to_numpy(dtype=float), 0.0, None)
        return pd.Series(1.0 - np.exp(-clipped / scale), index=values.index)

    max_pagerank = float(summary["pagerank"].max())
    centrality = summary["pagerank"] / max_pagerank if max_pagerank > 0 else summary["pagerank"] * 0.0
    evidence = (
        0.25 * saturate(summary["fan_in"], 5.0)
        + 0.25 * saturate(summary["fan_out"], 3.0)
        + 0.15 * saturate(summary["size"], 6.0)
        + 0.15 * summary["balanced_share"]
        + 0.10 * saturate(summary["degree"], 8.0)
        + 0.10 * centrality
    )
    cap = float(evidence.max())
    summary["risk_score"] = (evidence / cap).clip(0.0, 1.0) if cap > 0 else evidence * 0.0

    rows = []
    for record in summary.to_dict(orient="records"):
        reasons = []
        if record["fan_in"] >= 5:
            reasons.append("HIGH_FAN_IN")
        if record["fan_out"] >= 5:
            reasons.append("HIGH_FAN_OUT")
        if record["size"] >= 6:
            reasons.append("LARGE_CONNECTED_COMPONENT")
        if record["balanced_share"] > 0.5:
            reasons.append("RAPID_FUND_REDISTRIBUTION")
        rows.append(
            {
                "community_id": record["community_id"],
                "size": int(record["size"]),
                "risk_score": float(record["risk_score"]),
                "reason_codes": reasons,
            }
        )
    return pd.DataFrame(rows, columns=columns)


def transaction_graph_features(transactions: pd.DataFrame) -> pd.DataFrame:
    """Attach strictly prior account activity features to each event."""
    in_degree: defaultdict[str, int] = defaultdict(int)
    out_degree: defaultdict[str, int] = defaultdict(int)
    out = []
    ordered = transactions.sort_values(["event_time", "transaction_id"])
    # Batch equal timestamps: every row at T uses a graph containing events < T.
    for event_time, batch in ordered.groupby("event_time", sort=True):
        for row in batch.itertuples(index=False):
            src, dst = str(row.source_account), str(row.dest_account)
            out.append(
                {
                    "transaction_id": row.transaction_id,
                    "src_prior_out_degree": out_degree[src],
                    "src_prior_in_degree": in_degree[src],
                    "dst_prior_in_degree": in_degree[dst],
                    "dst_prior_out_degree": out_degree[dst],
                    "cutoff": float(event_time),
                }
            )
        for row in batch.itertuples(index=False):
            src, dst = str(row.source_account), str(row.dest_account)
            out_degree[src] += 1
            in_degree[dst] += 1
    return pd.DataFrame(out)
