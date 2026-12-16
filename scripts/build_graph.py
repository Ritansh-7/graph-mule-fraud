"""Build graph features and deterministic communities from canonical Parquet.

Examples:
    python scripts/build_graph.py --dataset paysim
    python scripts/build_graph.py --dataset synthetic
    python scripts/build_graph.py --dataset ieee-cis --heterogeneous
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.graph.analytics import account_features, community_assignments, community_risk
from fraud_platform.graph.build import (
    build_account_graph,
    build_ieee_heterograph,
    build_transaction_heterograph,
)
from fraud_platform.risk.accounts import score_accounts
from fraud_platform.risk.evaluation import ring_recovery_metrics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset", choices=["paysim", "synthetic", "ieee-cis", "ulb"], required=True
    )
    parser.add_argument(
        "--cutoff", type=float, default=None, help="Use only graph edges earlier than cutoff"
    )
    parser.add_argument(
        "--heterogeneous", action="store_true", help="Build IEEE transaction-attribute graph"
    )
    parser.add_argument(
        "--transaction-centric",
        action="store_true",
        help="Write account→transaction→account graph tables",
    )
    parser.add_argument("--min-support", type=int, default=5)
    parser.add_argument("--max-fraction", type=float, default=0.5)
    args = parser.parse_args()
    if args.heterogeneous and args.dataset != "ieee-cis":
        raise ValueError("--heterogeneous is reserved for IEEE-CIS transaction attributes")
    if args.dataset == "ulb" and not args.heterogeneous:
        raise ValueError(
            "ULB has no account identities; graph construction is intentionally disabled"
        )
    settings = get_settings()
    input_path = settings.data_dir / "interim" / args.dataset / "transactions.parquet"
    if not input_path.exists():
        raise FileNotFoundError(
            f"Run scripts/ingest_data.py --dataset {args.dataset} first: {input_path}"
        )
    tx = pd.read_parquet(input_path)
    out = settings.data_dir / "processed" / args.dataset / "graph"
    out.mkdir(parents=True, exist_ok=True)

    if args.transaction_centric:
        if args.dataset == "ulb":
            raise ValueError("ULB has no account identities; no graph is constructed")
        graph = build_transaction_heterograph(tx)
        nodes = pd.DataFrame([{"node_id": n, **attrs} for n, attrs in graph.nodes(data=True)])
        edges = pd.DataFrame(
            [{"src": u, "dst": v, **attrs} for u, v, attrs in graph.edges(data=True)]
        )
        nodes.to_parquet(out / "transaction_nodes.parquet", index=False)
        edges.to_parquet(out / "transaction_edges.parquet", index=False)
        print(
            json.dumps(
                {"node_count": graph.number_of_nodes(), "edge_count": graph.number_of_edges()},
                indent=2,
            )
        )
        return

    if args.heterogeneous:
        graph = build_ieee_heterograph(
            tx, min_support=args.min_support, max_fraction=args.max_fraction
        )
        nodes = pd.DataFrame([{"node_id": n, **attrs} for n, attrs in graph.nodes(data=True)])
        edges = pd.DataFrame(
            [{"src": u, "dst": v, **attrs} for u, v, attrs in graph.edges(data=True)]
        )
        nodes.to_parquet(out / "hetero_nodes.parquet", index=False)
        edges.to_parquet(out / "hetero_edges.parquet", index=False)
        summary = {
            "dataset": args.dataset,
            "node_count": graph.number_of_nodes(),
            "edge_count": graph.number_of_edges(),
            "min_support": args.min_support,
            "max_fraction": args.max_fraction,
            "source_rows": len(tx),
        }
    else:
        repository = build_account_graph(tx)
        cutoff = args.cutoff if args.cutoff is not None else float(tx.event_time.max()) + 1
        features = account_features(repository, cutoff)
        assignments = community_assignments(repository, cutoff)
        feature_dir = out / "snapshots" / str(int(cutoff))
        feature_dir.mkdir(parents=True, exist_ok=True)
        features.to_parquet(feature_dir / "account_features.parquet", index=False)
        assignments.to_parquet(feature_dir / "communities.parquet", index=False)
        candidate_scores = score_accounts(features)
        community_frame = features.merge(assignments, on=["account_id", "cutoff"], how="left")
        community_scores_frame = community_risk(community_frame)
        community_scores_frame.to_json(
            feature_dir / "community_risk.json", orient="records", indent=2
        )

        # Hybrid fusion: ML transaction model + graph risk (see configs/application/default.yaml).
        model_path = (
            settings.artifact_dir / "models" / args.dataset / f"{args.dataset}_random_forest.joblib"
        )
        if args.dataset == "paysim" and model_path.exists():
            import joblib

            from fraud_platform.features.transaction_features import (
                engineer_paysim_features,
                get_feature_columns,
            )
            from fraud_platform.risk.accounts import fuse_hybrid_account_risk

            engineered = engineer_paysim_features(tx)
            feature_columns = get_feature_columns(engineered)
            model = joblib.load(model_path)
            probabilities = model.predict_proba(engineered[feature_columns])[:, 1]
            endpoints = pd.concat(
                [
                    pd.Series(probabilities, index=engineered["source_account"].astype(str).values),
                    pd.Series(probabilities, index=engineered["dest_account"].astype(str).values),
                ]
            )
            # Highest ML fraud probability among the account's transactions.
            ml_probabilities = endpoints.groupby(level=0).max()
            community_scores = dict(
                zip(
                    community_scores_frame["community_id"].astype(str),
                    community_scores_frame["risk_score"].astype(float),
                    strict=True,
                )
            )
            account_communities = dict(
                zip(
                    assignments["account_id"].astype(str),
                    assignments["community_id"].astype(str),
                    strict=True,
                )
            )
            candidate_scores = fuse_hybrid_account_risk(
                candidate_scores,
                ml_probabilities,
                community_scores,
                account_communities,
                graph_weight=settings.risk_graph_weight,
                review_threshold=settings.risk_review_threshold,
            )
            models_used = [str(model_path.relative_to(settings.data_dir.parent))]
        else:
            models_used = []
        candidate_scores.to_parquet(feature_dir / "account_risk.parquet", index=False)
        summary = {
            "dataset": args.dataset,
            "node_count": repository.graph.number_of_nodes(),
            "edge_count": repository.graph.number_of_edges(),
            "cutoff_exclusive": cutoff,
            "community_count": int(assignments.community_id.nunique())
            if not assignments.empty
            else 0,
            "candidate_accounts": int((candidate_scores.account_risk >= 0.5).sum()),
            "risk_fusion": "hybrid" if models_used else "graph_heuristic",
            "models_used": models_used,
        }
        accounts_path = settings.data_dir / "interim" / args.dataset / "accounts.parquet"
        if args.dataset == "synthetic" and accounts_path.exists():
            accounts = pd.read_parquet(accounts_path)
            summary["synthetic_ring_recovery"] = ring_recovery_metrics(assignments, accounts)
    report_path = out / "build_report.json"
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
