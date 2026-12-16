"""Generate visual EDA, dictionary, and findings for the ULB credit-card CSV."""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from fraud_platform.common.config import get_settings


def main() -> None:
    settings = get_settings()
    source = settings.data_dir / "raw" / "ulb" / "creditcard.csv"
    if not source.exists():
        raise FileNotFoundError(f"Expected supplied Kaggle CSV at {source}")
    frame = pd.read_csv(source)
    output = settings.report_dir / "eda" / "ulb"
    output.mkdir(parents=True, exist_ok=True)

    labels = frame["Class"].astype(int)
    duplicate_mask = frame.duplicated()
    fraud = frame.loc[labels == 1]
    normal = frame.loc[labels == 0]
    counts = labels.value_counts().sort_index()
    prevalence = float(labels.mean())
    time_bins = pd.cut(frame.Time, bins=20, include_lowest=True)
    fraud_by_time = frame.assign(_label=labels).groupby(time_bins, observed=False)._label.mean()

    dictionary = {
        "source": "Kaggle Credit Card Fraud Detection, Machine Learning Group ULB",
        "source_file": source.name,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "ingested_at_utc": datetime.now(UTC).isoformat(),
        "license_note": "Check and follow the Kaggle dataset page terms; the CSV itself does not establish redistribution rights.",
        "columns": {
            "Time": "Seconds elapsed between this transaction and the first transaction in the dataset; not a calendar timestamp.",
            **{
                f"V{i}": "An anonymized PCA-transformed numeric feature; individual component meaning is unavailable."
                for i in range(1, 29)
            },
            "Amount": "Transaction amount in the source dataset currency units; currency metadata is not included in the CSV.",
            "Class": "Binary target: 0 legitimate, 1 fraud.",
        },
    }
    (output / "data_dictionary.json").write_text(json.dumps(dictionary, indent=2), encoding="utf-8")

    data_report = {
        **dictionary,
        "rows": int(len(frame)),
        "columns_count": int(len(frame.columns)),
        "dtypes": {name: str(dtype) for name, dtype in frame.dtypes.items()},
        "missing_by_column": {name: int(value) for name, value in frame.isna().sum().items()},
        "duplicate_rows": int(duplicate_mask.sum()),
        "duplicate_rows_by_class": {
            str(key): int(value) for key, value in labels[duplicate_mask].value_counts().items()
        },
        "class_counts": {str(key): int(value) for key, value in counts.items()},
        "fraud_rate": prevalence,
        "amount_quantiles": {
            str(key): float(value)
            for key, value in frame.Amount.quantile([0, 0.5, 0.9, 0.99, 1]).items()
        },
        "time_min": float(frame.Time.min()),
        "time_max": float(frame.Time.max()),
        "fraud_amount_median": float(fraud.Amount.median()),
        "legitimate_amount_median": float(normal.Amount.median()),
        "fraud_time_bin_rates": [None if pd.isna(v) else float(v) for v in fraud_by_time.to_list()],
        "limitations": [
            "V1-V28 are anonymized PCA components; their original semantics are unavailable.",
            "The data has no customer or account identity, so customer velocity and graph features cannot be inferred.",
            "Time is relative elapsed seconds and the source provides no calendar timestamps.",
            "This is a historical benchmark; streaming tests are simulations over held-out rows.",
            "Only 492 fraud examples are present; temporal holdout estimates and thresholds can be unstable.",
        ],
    }
    (output / "eda_report.json").write_text(json.dumps(data_report, indent=2), encoding="utf-8")

    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(
        ["Legitimate", "Fraud"],
        [int(counts.get(0, 0)), int(counts.get(1, 0))],
        color=["#4C78A8", "#E45756"],
    )
    ax.set(title=f"Class balance (fraud rate {prevalence:.3%})", ylabel="Transactions")
    fig.tight_layout()
    fig.savefig(output / "class_balance.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(np.log1p(normal.Amount), bins=60, alpha=0.65, label="Legitimate", density=True)
    ax.hist(np.log1p(fraud.Amount), bins=60, alpha=0.65, label="Fraud", density=True)
    ax.set(title="Log-transformed transaction amount", xlabel="log1p(Amount)", ylabel="Density")
    ax.legend()
    fig.tight_layout()
    fig.savefig(output / "amount_distribution.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(range(len(fraud_by_time)), fraud_by_time.to_numpy(), marker="o", color="#E45756")
    ax.set(
        title="Fraud rate over relative-time bins", xlabel="Ordered time bin", ylabel="Fraud rate"
    )
    fig.tight_layout()
    fig.savefig(output / "fraud_rate_by_time.png", dpi=150)
    plt.close(fig)

    selected = ["V1", "V2", "V3", "V4", "V10", "V14", "V17", "V28"]
    fig, axes = plt.subplots(2, 4, figsize=(13, 6))
    for axis, column in zip(axes.flat, selected, strict=True):
        axis.hist(normal[column], bins=45, density=True, alpha=0.55, label="Legitimate")
        axis.hist(fraud[column], bins=45, density=True, alpha=0.55, label="Fraud")
        axis.set_title(column)
    axes.flat[0].legend(fontsize=8)
    fig.suptitle("Selected anonymized PCA features by class (not business semantics)")
    fig.tight_layout()
    fig.savefig(output / "pca_feature_distributions.png", dpi=150)
    plt.close(fig)

    corr = frame.corr(numeric_only=True)
    fig, ax = plt.subplots(figsize=(10, 8))
    image = ax.imshow(corr, cmap="coolwarm", vmin=-1, vmax=1, aspect="auto")
    ax.set_xticks(range(len(corr.columns)), corr.columns, rotation=90, fontsize=6)
    ax.set_yticks(range(len(corr.columns)), corr.columns, fontsize=6)
    ax.set_title("Feature correlation matrix")
    fig.colorbar(image, ax=ax, shrink=0.75)
    fig.tight_layout()
    fig.savefig(output / "correlation_heatmap.png", dpi=160)
    plt.close(fig)

    findings = [
        f"Fraud prevalence is {prevalence:.3%}; accuracy is therefore a misleading headline metric.",
        "Use Time-ordered evaluation as the primary simulation; stratified random results can be supplementary only.",
        "Amounts are right-skewed; log1p is available as a candidate transform fitted consistently for train and inference.",
        "V1-V28 are PCA components; plots show statistical differences only and do not reveal their original meaning.",
        "No customer IDs are present, so account-level velocity, customer histories, and graph features are unsupported.",
        f"The raw CSV contains {data_report['duplicate_rows']} exact duplicate rows; raw and canonical records are retained for benchmark parity, and the duplicate count is reported rather than silently dropping events.",
    ]
    (output / "findings.md").write_text(
        "# ULB Credit Card Fraud EDA\n\n"
        + "\n".join(f"- {line}" for line in findings)
        + "\n\nAll figures in this directory are generated by `scripts/eda_ulb.py`.\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "rows": len(frame),
                "fraud": int(labels.sum()),
                "fraud_rate": prevalence,
                "output": str(output),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
