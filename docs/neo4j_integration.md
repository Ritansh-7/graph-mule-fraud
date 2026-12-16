# Neo4j Integration Guide

This guide explains how to integrate Neo4j with the MuleFraud platform for advanced graph visualization and Bloom-style investigations.

## Prerequisites

1. **Install Neo4j Desktop or Neo4j Community Edition**
   - Download from: https://neo4j.com/download/
   - For local development, Neo4j Desktop is recommended

2. **Start Neo4j Server**
   ```bash
   # If using Neo4j Desktop, start the database from the UI
   # If using command line:
   neo4j start
   ```

3. **Install Python Dependencies**
   ```powershell
   cd D:\MuleFraud
   uv pip install --python .venv\Scripts\python.exe -e ".[graph]"
   ```

## Configuration

1. **Update .env file**
   Copy `.env.example` to `.env` and update Neo4j settings:
   ```env
   NEO4J_URI=bolt://localhost:7687
   NEO4J_USER=neo4j
   NEO4J_PASSWORD=your_password
   NEO4J_DATABASE=fraud
   ```

2. **Install APOC Plugin (Required for batch imports)**
   - In Neo4j Desktop: Right-click your database → Plugins → Install APOC
   - Or download from: https://github.com/neo4j-contrib/neo4j-apoc-procedures/releases

3. **Optional: Install Graph Data Science (GDS) Library**
   - For advanced graph algorithms (PageRank, Louvain, etc.)
   - In Neo4j Desktop: Right-click your database → Plugins → Install Graph Data Science

## Workflow

### 1. Ingest and Build Graph Data

```powershell
# For synthetic data
uv run --active python scripts/ingest_data.py --dataset synthetic
uv run --active python scripts/build_graph.py --dataset synthetic

# For PaySim data
uv run --active python scripts/ingest_data.py --dataset paysim
uv run --active python scripts/build_graph.py --dataset paysim

# For IEEE-CIS with heterogeneous graph
uv run --active python scripts/ingest_data.py --dataset ieee-cis
uv run --active python scripts/build_graph.py --dataset ieee-cis --heterogeneous
```

### 2. Export to Neo4j

```powershell
# Export synthetic graph (clears existing data)
uv run --active python scripts/export_to_neo4j.py --dataset synthetic --clear

# Export PaySim graph
uv run --active python scripts/export_to_neo4j.py --dataset paysim

# Export IEEE-CIS heterogeneous graph
uv run --active python scripts/export_to_neo4j.py --dataset ieee-cis --heterogeneous

# Export with specific snapshot cutoff
uv run --active python scripts/export_to_neo4j.py --dataset synthetic --cutoff 1234567890.0
```

### 3. Access Neo4j Browser

Open Neo4j Browser at: http://localhost:7474

#### Example Cypher Queries

```cypher
// Show all high-risk accounts
MATCH (a:Account)
WHERE a.account_risk >= 0.8
RETURN a.account_id, a.account_risk, a.community_id
ORDER BY a.account_risk DESC
LIMIT 20

// Show account neighborhoods
MATCH (a:Account {account_id: 'A001'})-[r:TRANSFER]-(b:Account)
RETURN a, r, b

// Show community members
MATCH (a:Account {community_id: 'community-000042'})
RETURN a.account_id, a.account_risk
ORDER BY a.account_risk DESC

// Find accounts with high fan-in
MATCH (a:Account)<-[r:TRANSFER]-(other:Account)
WITH a, count(r) as inbound_count
WHERE inbound_count > 5
RETURN a.account_id, inbound_count, a.account_risk
ORDER BY inbound_count DESC
```

### 4. Use Enhanced Dashboard

```powershell
# Run the enhanced KYC-style dashboard
uv run --active streamlit run dashboard/app_enhanced.py
```

The enhanced dashboard includes:
- Dark theme with green accents (KYC-style)
- Sidebar navigation with Workspace, AML Screening, Cases, System sections
- Case management view with header, tabs, and detailed sections
- Entity network visualization
- Investigation timeline
- Evidence pool
- Ring cluster analysis modal

## Neo4j Bloom Integration

Neo4j Bloom is a graph visualization tool that provides perspectives for domain-specific investigations.

### Setting Up Bloom

1. **Install Bloom** (if using Neo4j Desktop)
   - Right-click your database → Plugins → Install Bloom

2. **Create a Perspective**
   - Open Bloom: http://localhost:7474/bloom
   - Create a new perspective called "Fraud Investigation"

3. **Define Search Phrases**

   Example search phrases for fraud investigation:
   ```
   Show accounts with risk score > 0.8
   ```
   Cypher:
   ```cypher
   MATCH (a:Account)
   WHERE a.account_risk > 0.8
   RETURN a
   ```

   ```
   Display community <community_id>
   ```
   Cypher:
   ```cypher
   MATCH (a:Account {community_id: $community_id})
   RETURN a
   ```

   ```
   Find money flow from account <account_id>
   ```
   Cypher:
   ```cypher
   MATCH path = (a:Account {account_id: $account_id})-[:TRANSFER*1..3]-(b:Account)
   RETURN path
   ```

4. **Styling Rules**
   - High-risk accounts (risk >= 0.8): Red color
   - Medium-risk accounts (0.5 <= risk < 0.8): Orange color
   - Low-risk accounts (risk < 0.5): Green color
   - Transaction edges: Weighted by amount

## Data Model

### Account Graph (PaySim/Synthetic)

**Nodes:**
- `Account`: `{account_id, node_type, first_seen, last_seen, community_id, account_risk, reason_codes, risk_category}`
- `Merchant`: `{merchant_id, node_type, first_seen, last_seen}`

**Relationships:**
- `:TRANSFER`: `{edge_id, event_time, amount, tx_type, label_fraud}`

### Heterogeneous Graph (IEEE-CIS)

**Nodes:**
- `Transaction`: `{node_id, node_type, event_time}`
- Attribute nodes: `{node_id, node_type, field, value}`

**Relationships:**
- `:INITIATED`, `:RECEIVED_BY`: Between accounts and transactions
- `:HAS_<FIELD>`: Between transactions and attributes

## Troubleshooting

### Connection Issues

If you get "Unable to connect to Neo4j":
1. Verify Neo4j is running: `neo4j status`
2. Check URI in .env matches your Neo4j configuration
3. Verify password is correct

### APOC Plugin Not Found

If batch imports fail:
1. Install APOC plugin in Neo4j Desktop
2. Restart Neo4j database
3. Verify installation: `CALL apoc.help('create')`

### Memory Issues

For large graphs:
1. Increase Neo4j heap size in `neo4j.conf`:
   ```
   dbms.memory.heap.initial_size=2g
   dbms.memory.heap.max_size=4g
   ```
2. Use smaller batch sizes in `neo4j_export.py`
3. Export with snapshot cutoff to limit data

## Architecture

```
┌─────────────────┐
│  Parquet Files  │
│  (Canonical)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ NetworkX Graph  │
│  (Python)       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ export_to_      │
│ neo4j.py        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Neo4j DB      │
│  (bolt://...)   │
└────────┬────────┘
         │
    ┌────┴────┐
    ▼         ▼
┌──────┐  ┌─────────┐
│Bloom │  │  API    │
│ UI   │  │ Queries │
└──────┘  └─────────┘
```

## Next Steps

1. **Set up Neo4j locally** and test the export workflow
2. **Configure Bloom perspectives** for your investigation use cases
3. **Embed Bloom** in Streamlit (if Bloom API is available) or use Neo4j Browser
4. **Add API endpoints** for Neo4j queries in FastAPI
5. **Implement real-time sync** for streaming transaction updates
