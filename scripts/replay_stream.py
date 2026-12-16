"""Replay a small canonical dataset sample through the local async processor."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.risk.hybrid import HybridRiskEngine
from fraud_platform.streaming.processor import LocalEventProcessor, replay


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset", choices=["paysim", "synthetic", "ulb", "ieee-cis"], default="synthetic"
    )
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()
    settings = get_settings()
    path = settings.data_dir / "interim" / args.dataset / "transactions.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Run scripts/ingest_data.py --dataset {args.dataset} first")
    tx = pd.read_parquet(path).sort_values(["event_time", "transaction_id"]).head(args.limit)
    engine = HybridRiskEngine(
        settings.risk_review_threshold,
        settings.risk_hold_threshold,
        graph_weight=settings.risk_graph_weight,
    )
    seen_edges: list[tuple[float, str, str]] = []

    async def score(event: dict) -> dict:
        prior_in = sum(
            dst == event["dest_account"] and t < event["event_time"] for t, _, dst in seen_edges
        )
        prior_out = sum(
            src == event["source_account"] and t < event["event_time"] for t, src, _ in seen_edges
        )
        graph_risk = min(0.8, 0.08 * (prior_in >= 4) + 0.08 * (prior_out >= 4))
        tx_prob = min(0.95, float(event["amount"]) / (float(event["amount"]) + 100_000))
        return engine.score(
            tx_prob,
            destination_account_risk=graph_risk,
            simulated=True,
            reason_codes=["DEMO_AMOUNT_HEURISTIC"] if tx_prob > 0.3 else [],
        ).to_dict()

    async def graph_update(event: dict) -> None:
        seen_edges.append((event["event_time"], event["source_account"], event["dest_account"]))

    processor = LocalEventProcessor(score, graph_update)
    events = [
        {
            "event_id": row.transaction_id,
            "event_time": float(row.event_time),
            "amount": float(row.amount),
            "source_account": str(row.source_account),
            "dest_account": str(row.dest_account),
        }
        for row in tx.itertuples(index=False)
    ]
    state = await replay(events, processor)
    decisions: dict[str, int] = {}
    for record in state.processed:
        decision = record["result"]["decision"]
        decisions[decision] = decisions.get(decision, 0) + 1
    print(
        {
            "dataset": args.dataset,
            "events": len(events),
            "processed": len(state.processed),
            "failed": len(state.failures),
            "decisions": decisions,
            "note": "Demo amount heuristic, not a trained model.",
        }
    )


if __name__ == "__main__":
    asyncio.run(main())
