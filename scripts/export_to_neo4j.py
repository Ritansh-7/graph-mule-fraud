"""Export canonical graph data to Neo4j for Bloom visualization.

Examples:
    python scripts/export_to_neo4j.py --dataset synthetic
    python scripts/export_to_neo4j.py --dataset paysim --clear
    python scripts/export_to_neo4j.py --dataset ieee-cis --heterogeneous
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fraud_platform.graph.neo4j_export import export_to_neo4j


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Export canonical graph data to Neo4j for Bloom visualization"
    )
    parser.add_argument(
        "--dataset", choices=["paysim", "synthetic", "ieee-cis"], required=True
    )
    parser.add_argument(
        "--cutoff", type=float, default=None, help="Snapshot cutoff for temporal graphs"
    )
    parser.add_argument(
        "--clear", action="store_true", help="Clear Neo4j database before export"
    )
    parser.add_argument(
        "--heterogeneous",
        action="store_true",
        help="Export heterogeneous transaction-attribute graph (IEEE-CIS only)",
    )
    args = parser.parse_args()

    if args.heterogeneous and args.dataset != "ieee-cis":
        raise ValueError("--heterogeneous is reserved for IEEE-CIS dataset")

    export_to_neo4j(
        dataset=args.dataset,
        cutoff=args.cutoff,
        clear=args.clear,
        heterogeneous=args.heterogeneous,
    )


if __name__ == "__main__":
    main()
