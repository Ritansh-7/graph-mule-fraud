"""Export NetworkX graphs to Neo4j for Bloom visualization and advanced queries."""

from __future__ import annotations

import logging
from typing import Any

import pandas as pd
from neo4j import GraphDatabase

from fraud_platform.common.config import get_settings

logger = logging.getLogger(__name__)


class Neo4jExporter:
    """Export NetworkX graph data to Neo4j with proper property mapping."""

    def __init__(self, uri: str, user: str, password: str, database: str = "neo4j") -> None:
        self.driver = GraphDatabase.driver(uri, auth=(user, password))
        self.database = database

    def close(self) -> None:
        self.driver.close()

    def _execute(self, query: str, **params: Any) -> list[dict[str, Any]]:
        with self.driver.session(database=self.database) as session:
            result = session.run(query, **params)
            return [record.data() for record in result]

    def clear_database(self) -> None:
        """Remove all nodes and relationships from the database."""
        self._execute("MATCH (n) DETACH DELETE n")
        logger.info("Cleared Neo4j database")

    def create_constraints(self) -> None:
        """Create uniqueness constraints for nodes."""
        constraints = [
            "CREATE CONSTRAINT account_id_unique IF NOT EXISTS FOR (a:Account) REQUIRE a.account_id IS UNIQUE",
            "CREATE CONSTRAINT merchant_id_unique IF NOT EXISTS FOR (m:Merchant) REQUIRE m.merchant_id IS UNIQUE",
            "CREATE CONSTRAINT transaction_id_unique IF NOT EXISTS FOR (t:Transaction) REQUIRE t.transaction_id IS UNIQUE",
        ]
        for constraint in constraints:
            try:
                self._execute(constraint)
                logger.info(f"Created constraint: {constraint}")
            except Exception as e:
                logger.warning(f"Constraint may already exist: {e}")

    def export_account_graph(
        self,
        nodes: pd.DataFrame,
        edges: pd.DataFrame,
        communities: pd.DataFrame | None = None,
        account_risk: pd.DataFrame | None = None,
    ) -> None:
        """Export account transfer graph to Neo4j.

        Args:
            nodes: DataFrame with node_id, node_type, first_seen, last_seen
            edges: DataFrame with src, dst, edge_id, edge_type, event_time, amount, tx_type, label_fraud
            communities: Optional DataFrame with account_id, community_id, cutoff
            account_risk: Optional DataFrame with account_id, account_risk, reason_codes
        """
        self.create_constraints()

        logger.info(f"Exporting {len(nodes)} nodes and {len(edges)} edges to Neo4j")

        batch_size = 1000

        for idx in range(0, len(nodes), batch_size):
            batch = nodes.iloc[idx : idx + batch_size]
            self._execute(
                """
                UNWIND $batch AS row
                CALL apoc.create.node(
                    CASE row.node_type
                        WHEN 'account' THEN ['Account']
                        WHEN 'merchant' THEN ['Merchant']
                        ELSE ['Entity']
                    END,
                    {
                        account_id: CASE row.node_type WHEN 'account' THEN row.node_id ELSE null END,
                        merchant_id: CASE row.node_type WHEN 'merchant' THEN row.node_id ELSE null END,
                        node_id: row.node_id,
                        node_type: row.node_type,
                        first_seen: row.first_seen,
                        last_seen: row.last_seen
                    }
                ) YIELD node
                RETURN count(*) AS created
                """,
                batch=batch.to_dict("records"),
            )
        logger.info(f"Created {len(nodes)} nodes")

        for idx in range(0, len(edges), batch_size):
            batch = edges.iloc[idx : idx + batch_size]
            self._execute(
                """
                UNWIND $batch AS row
                MATCH (src {node_id: row.src})
                MATCH (dst {node_id: row.dst})
                CALL apoc.create.relationship(src, row.edge_type, {
                    edge_id: row.edge_id,
                    event_time: row.event_time,
                    amount: row.amount,
                    tx_type: row.tx_type,
                    label_fraud: row.label_fraud
                }, dst) YIELD rel
                RETURN count(*) AS created
                """,
                batch=batch.to_dict("records"),
            )
        logger.info(f"Created {len(edges)} edges")

        if communities is not None and not communities.empty:
            for idx in range(0, len(communities), batch_size):
                batch = communities.iloc[idx : idx + batch_size]
                self._execute(
                    """
                    UNWIND $batch AS row
                    MATCH (a {account_id: row.account_id})
                    SET a.community_id = row.community_id, a.cutoff = row.cutoff
                    RETURN count(*) AS updated
                    """,
                    batch=batch.to_dict("records"),
                )
            logger.info(f"Updated {len(communities)} community assignments")

        if account_risk is not None and not account_risk.empty:
            for idx in range(0, len(account_risk), batch_size):
                batch = account_risk.iloc[idx : idx + batch_size]
                self._execute(
                    """
                    UNWIND $batch AS row
                    MATCH (a {account_id: row.account_id})
                    SET a.account_risk = row.account_risk,
                        a.reason_codes = row.reason_codes,
                        a.risk_category = CASE
                            WHEN row.account_risk >= 0.8 THEN 'HIGH'
                            WHEN row.account_risk >= 0.5 THEN 'MEDIUM'
                            ELSE 'LOW'
                        END
                    RETURN count(*) AS updated
                    """,
                    batch=batch.to_dict("records"),
                )
            logger.info(f"Updated {len(account_risk)} account risk scores")

    def export_transaction_heterograph(
        self, nodes: pd.DataFrame, edges: pd.DataFrame
    ) -> None:
        """Export transaction-attribute heterogeneous graph to Neo4j.

        Args:
            nodes: DataFrame with node_id, node_type, event_time, field (for attributes)
            edges: DataFrame with src, dst, edge_type, event_time, amount, tx_type
        """
        self.create_constraints()

        logger.info(f"Exporting {len(nodes)} nodes and {len(edges)} edges (heterogeneous)")

        batch_size = 1000

        for idx in range(0, len(nodes), batch_size):
            batch = nodes.iloc[idx : idx + batch_size]
            self._execute(
                """
                UNWIND $batch AS row
                CALL apoc.create.node(
                    [CASE row.node_type
                        WHEN 'transaction' THEN 'Transaction'
                        ELSE row.node_type
                    END],
                    {
                        node_id: row.node_id,
                        node_type: row.node_type,
                        event_time: row.event_time,
                        field: row.field
                    }
                ) YIELD node
                RETURN count(*) AS created
                """,
                batch=batch.to_dict("records"),
            )
        logger.info(f"Created {len(nodes)} nodes")

        for idx in range(0, len(edges), batch_size):
            batch = edges.iloc[idx : idx + batch_size]
            self._execute(
                """
                UNWIND $batch AS row
                MATCH (src {node_id: row.src})
                MATCH (dst {node_id: row.dst})
                CALL apoc.create.relationship(src, row.edge_type, {
                    event_time: row.event_time,
                    amount: row.amount,
                    tx_type: row.tx_type
                }, dst) YIELD rel
                RETURN count(*) AS created
                """,
                batch=batch.to_dict("records"),
            )
        logger.info(f"Created {len(edges)} edges")

    def create_graph_projections(self) -> None:
        """Create Neo4j graph projections for GDS algorithms."""
        projections = [
            """
            CALL gds.graph.project.cypher(
                'account_graph',
                'MATCH (n:Account) RETURN id(n) AS id',
                'MATCH (a:Account)-[r:TRANSFER]->(b:Account) RETURN id(a) AS source, id(b) AS target, r.amount AS weight',
                {}
            )
            """,
        ]
        for projection in projections:
            try:
                self._execute(projection)
                logger.info(f"Created graph projection")
            except Exception as e:
                logger.warning(f"Graph projection may already exist or GDS not installed: {e}")


def export_to_neo4j(
    dataset: str,
    cutoff: float | None = None,
    clear: bool = False,
    heterogeneous: bool = False,
) -> None:
    """Export canonical graph data to Neo4j.

    Args:
        dataset: Dataset name (paysim, synthetic, ieee-cis)
        cutoff: Optional snapshot cutoff for temporal graphs
        clear: Whether to clear the database before export
        heterogeneous: Whether to export heterogeneous transaction-attribute graph
    """
    settings = get_settings()
    exporter = Neo4jExporter(
        uri=settings.neo4j_uri,
        user=settings.neo4j_user,
        password=settings.neo4j_password.get_secret_value(),
        database=settings.neo4j_database,
    )

    try:
        if clear:
            exporter.clear_database()

        base_path = settings.data_dir / "processed" / dataset / "graph"

        if heterogeneous:
            nodes_path = base_path / "hetero_nodes.parquet"
            edges_path = base_path / "hetero_edges.parquet"
            if not nodes_path.exists() or not edges_path.exists():
                raise FileNotFoundError(
                    f"Heterogeneous graph not found. Run build_graph.py with --heterogeneous first."
                )
            nodes = pd.read_parquet(nodes_path)
            edges = pd.read_parquet(edges_path)
            exporter.export_transaction_heterograph(nodes, edges)
        else:
            snapshot_dir = base_path / "snapshots"
            if not snapshot_dir.exists():
                raise FileNotFoundError(
                    f"Graph snapshots not found. Run build_graph.py for {dataset} first."
                )
            dirs = sorted(
                (p for p in snapshot_dir.iterdir() if p.is_dir()),
                key=lambda p: float(p.name),
            )
            if not dirs:
                raise FileNotFoundError("No snapshot directories found")
            folder = dirs[-1] if cutoff is None else snapshot_dir / str(int(cutoff))
            if not folder.exists():
                raise FileNotFoundError(f"Snapshot directory not found: {folder}")

            features = pd.read_parquet(folder / "account_features.parquet")
            communities = pd.read_parquet(folder / "communities.parquet")
            account_risk = pd.read_parquet(folder / "account_risk.parquet")

            nodes = pd.DataFrame(
                [
                    {
                        "node_id": row.account_id,
                        "node_type": "account",
                        "first_seen": 0.0,
                        "last_seen": row.cutoff,
                    }
                    for row in features.itertuples(index=False)
                ]
            )

            graph_repo_path = settings.data_dir / "interim" / dataset / "transactions.parquet"
            tx = pd.read_parquet(graph_repo_path)
            edges = pd.DataFrame(
                [
                    {
                        "src": str(row.source_account),
                        "dst": str(row.dest_account),
                        "edge_id": str(row.transaction_id),
                        "edge_type": "TRANSFER",
                        "event_time": float(row.event_time),
                        "amount": float(row.amount),
                        "tx_type": str(row.tx_type),
                        "label_fraud": None if pd.isna(row.label_fraud) else bool(row.label_fraud),
                    }
                    for row in tx.itertuples(index=False)
                    if pd.notna(row.source_account) and pd.notna(row.dest_account)
                ]
            )

            exporter.export_account_graph(nodes, edges, communities, account_risk)
            exporter.create_graph_projections()

        logger.info(f"Successfully exported {dataset} graph to Neo4j")

    finally:
        exporter.close()
