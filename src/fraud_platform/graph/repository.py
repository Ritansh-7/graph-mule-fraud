"""Small in-memory graph repository with prediction-time snapshots."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

import networkx as nx


@dataclass(frozen=True)
class GraphSnapshot:
    graph: nx.MultiDiGraph
    cutoff: float


class GraphRepository(Protocol):
    def neighbors(self, node_id: str, *, as_of: float | None = None) -> list[str]: ...
    def snapshot(self, cutoff: float) -> GraphSnapshot: ...
    def subgraph(
        self, node_ids: Iterable[str], *, as_of: float | None = None
    ) -> nx.MultiDiGraph: ...


class NetworkXGraphRepository:
    """NetworkX-backed directed multigraph; snapshots exclude events at cutoff."""

    def __init__(self, graph: nx.MultiDiGraph | None = None) -> None:
        self.graph = graph if graph is not None else nx.MultiDiGraph()

    def neighbors(self, node_id: str, *, as_of: float | None = None) -> list[str]:
        graph = self.snapshot(as_of).graph if as_of is not None else self.graph
        if node_id not in graph:
            return []
        return sorted(set(graph.predecessors(node_id)) | set(graph.successors(node_id)))

    def snapshot(self, cutoff: float) -> GraphSnapshot:
        """Return only edges with event_time < cutoff (strict to prevent self leakage)."""
        graph = nx.MultiDiGraph()
        for src, dst, key, attrs in self.graph.edges(keys=True, data=True):
            if float(attrs.get("event_time", float("inf"))) < cutoff:
                for node in (src, dst):
                    source_attrs = self.graph.nodes[node]
                    graph.add_node(node, node_type=source_attrs.get("node_type", "account"))
                    graph.nodes[node]["first_seen"] = min(
                        graph.nodes[node].get("first_seen", float("inf")),
                        float(attrs["event_time"]),
                    )
                    graph.nodes[node]["last_seen"] = max(
                        graph.nodes[node].get("last_seen", float("-inf")),
                        float(attrs["event_time"]),
                    )
                graph.add_edge(src, dst, key=key, **attrs)
        return GraphSnapshot(graph=graph, cutoff=cutoff)

    def subgraph(self, node_ids: Iterable[str], *, as_of: float | None = None) -> nx.MultiDiGraph:
        graph = self.snapshot(as_of).graph if as_of is not None else self.graph
        return graph.subgraph(list(node_ids)).copy()
