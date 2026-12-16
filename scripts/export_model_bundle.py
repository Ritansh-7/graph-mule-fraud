"""Export a selected local classifier with its feature contract and checksum.

This is an explicit model-selection step. The API only loads this bundle when
FRAUD_MODEL_PATH points to it; training never changes the serving model.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from fraud_platform.common.config import get_settings
from fraud_platform.data.storage.manifest import sha256_file
from fraud_platform.features.transaction_features import (
    engineer_paysim_features,
    engineer_ulb_features,
    get_feature_columns,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=["paysim", "ulb", "ieee-cis"], required=True)
    parser.add_argument(
        "--model",
        choices=["logistic_regression", "decision_tree", "random_forest", "xgboost"],
        required=True,
    )
    parser.add_argument("--version", required=True, help="Explicit immutable version label")
    args = parser.parse_args()
    if not args.version.replace("-", "").replace("_", "").isalnum():
        raise ValueError("version may contain only letters, digits, hyphen, and underscore")
    settings = get_settings()
    if args.dataset == "ieee-cis" and args.model != "xgboost":
        raise ValueError("IEEE-CIS currently has an XGBoost candidate only")
    model_name = (
        "ieee_cis_xgboost" if args.dataset == "ieee-cis" else f"{args.dataset}_{args.model}"
    )
    model_dir_name = "ieee-cis" if args.dataset == "ieee-cis" else args.dataset
    source = settings.artifact_dir / "models" / model_dir_name / f"{model_name}.joblib"
    report_path = settings.report_dir / "experiments" / args.dataset / f"{args.model}_report.json"
    interim_path = settings.data_dir / "interim" / model_dir_name / "transactions.parquet"
    for required in (source, report_path, interim_path):
        if not required.is_file():
            raise FileNotFoundError(required)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    threshold = float(report.get("threshold", report["metrics"].get("best_threshold", 0.5)))
    if args.dataset == "ieee-cis":
        manifest = json.loads((interim_path.parent / "manifest.json").read_text(encoding="utf-8"))
        source_checksums = sorted(
            f"{record['name']}:{record['sha256']}" for record in manifest["records"]
        )
        dataset_sha256 = hashlib.sha256("\n".join(source_checksums).encode()).hexdigest()
        feature_columns = [
            "amount",
            "log_amount",
            "event_time",
            "ProductCD",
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
        categorical_fields = feature_columns[3:]
        numeric_fields = feature_columns[:3]
        input_transform = "ieee_cis_transaction"
    else:
        raw_source = settings.data_dir / "raw" / args.dataset / "creditcard.csv"
        dataset_sha256 = sha256_file(raw_source if raw_source.exists() else interim_path)
        transactions = pd.read_parquet(interim_path)
        engineered = (
            engineer_ulb_features(transactions)
            if args.dataset == "ulb"
            else engineer_paysim_features(transactions)
        )
        feature_columns = get_feature_columns(engineered)
        categorical_fields = []
        numeric_fields = feature_columns
        input_transform = "ulb_credit_card" if args.dataset == "ulb" else "engineered_features"
    destination_dir = settings.artifact_dir / "serving"
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / f"{model_name}-{args.version}.joblib"
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite immutable model bundle: {destination}")
    shutil.copy2(source, destination)
    metadata = {
        "model_name": model_name,
        "dataset": args.dataset,
        "dataset_sha256": dataset_sha256,
        "model_version": args.version,
        "feature_columns": feature_columns,
        "threshold": threshold,
        "input_transform": input_transform,
        "categorical_fields": categorical_fields,
        "numeric_fields": numeric_fields,
        "validation_metrics": report["metrics"],
        "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
    }
    destination.with_suffix(".json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    print(json.dumps({"artifact": str(destination), **metadata}, indent=2))


if __name__ == "__main__":
    main()
