# Canonical Graph Schema

Graph tables are written under `data/processed/<dataset>/graph/`. Labels may be stored for evaluation but are never copied into graph features.

## Account transfer graph: PaySim and synthetic

`NetworkXGraphRepository` stores a directed `MultiDiGraph`. Each transaction is a separate directed edge, including repeated transfers between the same accounts.

### Nodes

| Attribute | Type | Meaning |
|---|---|---|
| `node_id` | string | Dataset-namespaced account or merchant ID |
| `node_type` | string | `account` or `merchant` |
| `first_seen` | numeric | Earliest included event in this snapshot |
| `last_seen` | numeric | Latest included event in this snapshot |

### Edges

| Attribute | Type | Meaning |
|---|---|---|
| `edge_id` | string | Canonical transaction ID |
| `src`, `dst` | string | Origin and destination node IDs |
| `edge_type` | string | `TRANSFER` |
| `event_time` | numeric | PaySim step or synthetic event time |
| `amount` | float | Transfer amount |
| `tx_type` | string | Original source transaction type |
| `label_fraud` | nullable boolean | Transaction target; retained for evaluation only |

## IEEE-CIS transaction-attribute graph

IEEE-CIS uses transaction nodes and shared attribute nodes. It has no invented money-transfer/account edges.

- Transaction node: `transaction:<transaction_id>`.
- Attribute node: `<field>:<value>`; field name remains part of the key.
- Edge: transaction to attribute with an explicit `HAS_<FIELD>` edge type.
- Missing values create no edge. Each field’s attribute values are retained only when support is at least `min_support` and frequency is no greater than `max_fraction`.

The adapter preserves identity/card/device/address/email values as relationship signals, not verified identities. The builder defaults to minimum support 5 and maximum prevalence 50%.

## Snapshot contract

`snapshot(cutoff)` includes only events with `event_time < cutoff`. Nodes are created from included edges, so future-only nodes do not leak into an earlier snapshot. Account feature rows carry the cutoff used to calculate them. Every transaction at one timestamp sees the same state before that timestamp’s events are applied.

## Output tables

- `account_features.parquet`: degrees, fan-in/out, amounts, turnover, PageRank, betweenness where tractable, reciprocal neighbors, and two-hop reach.
- `communities.parquet`: Louvain community assignment with cutoff.
- `account_risk.parquet`: heuristic investigation score and reason codes.
- Transaction-centric PaySim/synthetic: `transaction_nodes.parquet` and `transaction_edges.parquet`, built with `--transaction-centric`.
- IEEE-CIS: `hetero_nodes.parquet` and `hetero_edges.parquet`.
