"""Create a compact, reproducible EDA report from canonical transaction data."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings


def summarize(frame: pd.DataFrame, dataset: str) -> dict:
    """Summarize class balance, missingness, time, amounts, and transaction types."""
    result = {
        "dataset": dataset,
        "rows": int(len(frame)),
        "columns": list(frame.columns),
        "event_time": {
            "minimum": float(frame.event_time.min()),
            "maximum": float(frame.event_time.max()),
            "unique_values": int(frame.event_time.nunique()),
        },
        "missing_fraction": {
            str(column): float(value)
            for column, value in frame.isna().mean().sort_values(ascending=False).items()
        },
    }
    if "label_fraud" in frame:
        labels = frame.label_fraud.fillna(False).astype(bool)
        result["fraud"] = {
            "positive_count": int(labels.sum()),
            "positive_rate": float(labels.mean()),
        }
        if "tx_type" in frame:
            result["fraud_rate_by_type"] = {
                str(key): float(value)
                for key, value in frame.assign(_fraud=labels)
                .groupby("tx_type", dropna=False)
                ._fraud.mean()
                .items()
            }
    if "amount" in frame:
        amount = frame.amount.describe(percentiles=[0.5, 0.9, 0.99])
        result["amount"] = {str(key): float(value) for key, value in amount.items()}
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset", choices=["paysim", "ulb", "synthetic", "ieee-cis"], default="paysim"
    )
    args = parser.parse_args()
    settings = get_settings()
    path = settings.data_dir / "interim" / args.dataset / "transactions.parquet"
    if not path.exists():
        raise FileNotFoundError(f"Run scripts/ingest_data.py first: {path}")
    frame = pd.read_parquet(path)
    report = summarize(frame, args.dataset)
    output = settings.report_dir / "eda" / f"{args.dataset}_summary.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved EDA report: {output}")


if __name__ == "__main__":
    main()
