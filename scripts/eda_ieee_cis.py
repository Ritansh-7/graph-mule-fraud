"""Create IEEE-CIS-specific EDA tables, plots, and a concise findings report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from fraud_platform.common.config import get_settings

GRAPH_FIELDS = [
    "card1",
    "card2",
    "card3",
    "card4",
    "card5",
    "card6",
    "addr1",
    "addr2",
    "P_emaildomain",
    "R_emaildomain",
    "DeviceType",
    "DeviceInfo",
]


def main() -> None:
    settings = get_settings()
    source = settings.data_dir / "interim" / "ieee-cis" / "transactions.parquet"
    if not source.is_file():
        raise FileNotFoundError("Run scripts/ingest_data.py --dataset ieee-cis first")
    output = settings.report_dir / "eda" / "ieee-cis"
    output.mkdir(parents=True, exist_ok=True)

    frame = pd.read_parquet(source)
    labels = frame["label_fraud"].astype(int)
    attrs = pd.json_normalize(
        frame["attributes"].map(lambda item: item if isinstance(item, dict) else {})
    )
    selected = [field for field in GRAPH_FIELDS if field in attrs]
    attrs = attrs[selected]
    quality_path = settings.report_dir / "data_quality" / "ieee_cis_quality.json"
    quality_report = json.loads(quality_path.read_text(encoding="utf-8"))
    profile: dict = {
        "dataset": "IEEE-CIS Fraud Detection",
        "source_split": "train only",
        "rows": int(len(frame)),
        "fraud_count": int(labels.sum()),
        "legitimate_count": int((labels == 0).sum()),
        "fraud_rate": float(labels.mean()),
        "identity_match_rate": float(quality_report["checks"].get("identity_match_fraction", 0.0)),
        "device_attribute_coverage": float(
            attrs[[field for field in ["DeviceType", "DeviceInfo"] if field in attrs]]
            .notna()
            .any(axis=1)
            .mean()
        ),
        "transaction_time": {
            "minimum_seconds_from_reference": float(frame.event_time.min()),
            "maximum_seconds_from_reference": float(frame.event_time.max()),
            "distinct_values": int(frame.event_time.nunique()),
        },
        "amount_usd": {
            str(key): float(value)
            for key, value in frame.amount.describe(percentiles=[0.5, 0.9, 0.99]).items()
        },
        "attribute_fraud_rates": {},
        "attribute_missing_fraction": {name: float(attrs[name].isna().mean()) for name in selected},
    }
    for field in ["card4", "card6", "P_emaildomain", "R_emaildomain", "DeviceType", "DeviceInfo"]:
        if field not in attrs:
            continue
        joined = pd.DataFrame({"value": attrs[field], "fraud": labels})
        stats = joined.dropna(subset=["value"]).groupby("value").fraud.agg(["count", "mean"])
        stats = stats[stats["count"] >= 100].sort_values("mean", ascending=False)
        profile["attribute_fraud_rates"][field] = {
            str(value): {"rows": int(row["count"]), "fraud_rate": float(row["mean"])}
            for value, row in stats.head(20).iterrows()
        }

    plots = [
        (
            "class_balance.png",
            lambda: frame.assign(fraud=labels).fraud.value_counts().sort_index().plot.bar(),
        ),
        (
            "amount_by_label.png",
            lambda: frame.assign(fraud=labels).boxplot(
                column="amount", by="fraud", showfliers=False
            ),
        ),
        (
            "fraud_rate_by_product.png",
            lambda: (
                frame.assign(fraud=labels).groupby("tx_type").fraud.mean().sort_values().plot.bar()
            ),
        ),
    ]
    for filename, draw in plots:
        fig, ax = plt.subplots(figsize=(8, 4.5))
        plt.sca(ax)
        draw()
        ax.set_title(filename.removesuffix(".png").replace("_", " ").title())
        fig.tight_layout()
        fig.savefig(output / filename, dpi=150)
        plt.close(fig)

    time_bins = pd.qcut(frame.event_time, q=20, duplicates="drop")
    by_time = (
        pd.DataFrame({"time_bin": time_bins, "fraud": labels})
        .groupby("time_bin", observed=True)
        .fraud.agg(["count", "mean"])
    )
    profile["fraud_rate_by_time_bin"] = [
        {"bin": str(index), "rows": int(row["count"]), "fraud_rate": float(row["mean"])}
        for index, row in by_time.iterrows()
    ]
    profile_path = output / "eda_report.json"
    profile_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")

    fig, ax = plt.subplots(figsize=(10, 4.5))
    ax.plot(range(len(by_time)), by_time["mean"], marker="o", linewidth=1.5)
    ax.set(
        title="Fraud rate by chronological time bin", xlabel="Ordered time bin", ylabel="Fraud rate"
    )
    fig.tight_layout()
    fig.savefig(output / "fraud_rate_over_time.png", dpi=150)
    plt.close(fig)

    product_rates = (
        frame.assign(fraud=labels).groupby("tx_type").fraud.mean().sort_values(ascending=False)
    )
    findings = [
        "# IEEE-CIS EDA findings",
        "",
        f"- The labeled training set has {len(frame):,} transactions and {int(labels.sum()):,} fraud labels ({labels.mean():.3%}); accuracy alone would hide the rare-class problem.",
        f"- The identity join covers {profile['identity_match_rate']:.2%} of transactions. Missing identity attributes are retained as missing rather than imputed as shared entities.",
        f"- Amounts are right-skewed: median ${frame.amount.median():,.2f}, 99th percentile ${frame.amount.quantile(0.99):,.2f}, maximum ${frame.amount.max():,.2f}.",
        "- `TransactionDT` is a relative time offset, not a calendar date; use it for chronological validation only.",
        "- Product categories with the highest observed fraud rates: "
        + ", ".join(f"{key} ({value:.2%})" for key, value in product_rates.head(3).items())
        + ".",
        "- Card, device, address, and email-domain values are anonymized attributes. Shared values are graph signals, not verified shared identities.",
        "- This source contains no account-to-account transfer endpoints or authoritative mule/fraud-ring labels. Its graph experiment is transaction-to-attribute only.",
        "",
        "Plots and machine-readable metrics are saved beside this report. Source fields and competition-use constraints are documented in `docs/datasets/ieee_cis_data_dictionary.md`.",
    ]
    (output / "findings.md").write_text("\n".join(findings) + "\n", encoding="utf-8")
    print(f"Saved IEEE-CIS EDA to {output}")
    print(f"Rows: {len(frame):,}; fraud: {int(labels.sum()):,} ({labels.mean():.3%})")


if __name__ == "__main__":
    main()
