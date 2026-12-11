# Canonical Graph Schema

Two complementary representations are built per dataset. Both serialize to
Parquet/JSON under `data/processed/<dataset>/graph/`.

## 1. Account-transfer graph (PaySim, synthetic)

Directed multigraph: `G = (V, E)` where parallel edges keep per-transaction
attributes.

### Nodes

| field | type | notes |
|---|---|---|
| `node_id` | str | `acct:{nameOrig/nameDest}` for accounts; `merchant:{id}` for PaySim `M*` destinations (after verification) |
| `node_type` | str | `account` \| `merchant` |
| `source_dataset` | str | `paysim` / `synthetic` |
| `first_seen` | int | earliest event_time |
| `last_seen` | int | latest event_time |
| `attributes` | dict | aggregated stats only when snapshot-scoped |

### Edges (one per transaction)

| field | type | notes |
|---|---|---|
| `edge_id` | str | `{dataset}:{transaction_id}` |
| `src` | str | node_id |
| `dst` | str | node_id |
| `edge_type` | str | `TRANSFER` (PaySim types mapped) |
| `event_time` | int | `step` |
| `amount` | float | |
| `tx_type` | str | original `type` |
| `label_fraud` | bool | target — stored on edge, never a feature |

Direction is always origin → destination. Self-loops preserved if present.

## 2. Transaction-centric heterogeneous graph (all datasets)

```
Account ──INITIATED_BY──> Transaction <──RECEIVED_BY── Account
Account/attr nodes also link via dataset-specific relations
```

### Node types

- `account` — PaySim/synthetic accounts
- `transaction` — one node per transaction
- `card_attr`, `device_attr`, `addr_attr`, `email_attr` — IEEE-CIS only,
  keys namespaced by field: `card1:<hash>`, `deviceinfo:<value>`, ...

### Edge types

- `INITIATED` (account → transaction), `RECEIVED_BY` inverse stored as
  transaction → account for direction clarity
- IEEE-CIS: `HAS_CARD`, `HAS_DEVICE`, `HAS_ADDR`, `HAS_EMAIL` (transaction → attr)

### Edge attributes

`amount`, `event_time`, `tx_type`, `attributes` (JSON), `label_fraud`.

## 3. Storage abstraction

```python
class GraphRepository(Protocol):
    def add_node(self, node: GraphNode) -> None: ...
    def add_edge(self, edge: GraphEdge) -> None: ...
    def neighbors(self, node_id: str, *, as_of: int | None = None) -> ...: ...
    def subgraph(self, node_ids: Iterable[str], *, as_of: int | None = None): ...
    def snapshot(self, cutoff: int) -> GraphSnapshot: ...
```

Implementations:

- `NetworkXGraphRepository` — local dev/tests (default)
- `MockGraphRepository` — unit tests
- `NeptuneGraphRepository` — AWS only, Gremlin via `neptune` endpoint; not
  exercised until Milestone 15 and only with approval.

## 4. Snapshot semantics

A snapshot = graph restricted to `event_time <= cutoff` plus node/edge
aggregates computed within that window. Every graph feature table records
`cutoff` so leakage audits are possible.

## 5. IEEE-CIS cardinality rules

- Attribute value must appear in ≥ `min_support` (default 5) and ≤
  `max_fraction` (default 50%) of transactions to become a shared node;
  rarer values become transaction-local attributes; too-common values are
  dropped as uninformative.
- Missing values → no edge (absence is itself weak signal, captured by
  feature flags, not fake nodes).
