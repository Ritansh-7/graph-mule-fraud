"""Ingest raw dataset files → validated canonical Parquet.

Pipeline per dataset:
    raw CSV → chunked read → schema validation (Pandera) → adapter
           → canonical parquet (data/interim/<dataset>/transactions.parquet)
           → quality report (reports/data_quality/<dataset>_quality.json)

Usage:
    python scripts/ingest_data.py --dataset paysim [--sample 100000]
    python scripts/ingest_data.py --dataset ulb
    python scripts/ingest_data.py --dataset synthetic   # uses generated data
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from fraud_platform.common.config import get_settings  # noqa: E402
from fraud_platform.common.logging import get_logger, setup_logging  # noqa: E402
from fraud_platform.data.adapters import ieee_cis, paysim, ulb  # noqa: E402
from fraud_platform.data.storage.manifest import DatasetRecord, Manifest, sha256_file  # noqa: E402
from fraud_platform.data.validation import quality, schemas  # noqa: E402

log = get_logger(__name__)

IEEE_CIS_TRANSACTION_COLUMNS = [
    "TransactionID",
    "isFraud",
    "TransactionDT",
    "TransactionAmt",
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
]
IEEE_CIS_IDENTITY_COLUMNS = ["TransactionID", "DeviceType", "DeviceInfo"]


def _find_csv(directory: Path, pattern: str) -> Path | None:
    matches = sorted(directory.glob(pattern))
    return matches[0] if matches else None


def ingest_paysim(raw_dir: Path, interim_dir: Path, sample: int | None) -> None:
    import polars as pl

    csv_path = _find_csv(raw_dir, "*.csv")
    if csv_path is None:
        raw_match = _find_csv(raw_dir, "PS_*")
        if raw_match:
            csv_path = raw_match
        else:
            raise FileNotFoundError(f"No CSV found in {raw_dir}; run download_data.py first")
    log.info("Reading %s with Polars (sample=%s)", csv_path, sample)
    n_rows = sample if sample else None
    df = pl.read_csv(csv_path, n_rows=n_rows)
    log.info("Read %d rows from Polars", len(df))
    raw, report = quality.validate_dataframe(
        df.to_pandas(),
        schemas.PAYSIM_RAW_SCHEMA,
        "paysim",
        get_settings().report_dir / "data_quality" / "paysim_rejected.parquet",
    )
    if not report.valid_rows:
        raise ValueError("PaySim schema validation rejected all input rows")
    report.save(get_settings().report_dir / "data_quality" / "paysim_quality.json")
    canonical = paysim.adapt_paysim(raw)
    out = interim_dir / "paysim" / "transactions.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    canonical.to_parquet(out, index=False)
    log.info(
        "Wrote %d canonical rows → %s (rejected: %d)", len(canonical), out, report.rejected_rows
    )


def ingest_ulb(raw_dir: Path, interim_dir: Path) -> None:
    csv_path = _find_csv(raw_dir, "*.csv")
    if csv_path is None:
        raise FileNotFoundError(f"No CSV found in {raw_dir}")
    df = pd.read_csv(csv_path)
    valid, report = quality.validate_dataframe(
        df,
        schemas.ULB_RAW_SCHEMA,
        "ulb",
        get_settings().report_dir / "data_quality" / "ulb_rejected.parquet",
    )
    report.save(get_settings().report_dir / "data_quality" / "ulb_quality.json")
    canonical = ulb.adapt_ulb(valid)
    out = interim_dir / "ulb" / "transactions.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    canonical.to_parquet(out, index=False)
    log.info("Wrote %d canonical rows → %s", len(canonical), out)


def ingest_ieee_cis(raw_dir: Path, interim_dir: Path, sample: int | None) -> None:
    # Select the labeled training split explicitly. A glob can pick the
    # unlabeled test file first and silently produce an unusable ML dataset.
    tx_path = raw_dir / "train_transaction.csv"
    id_path = raw_dir / "train_identity.csv"
    if not tx_path.is_file():
        raise FileNotFoundError(f"Expected labeled IEEE-CIS file: {tx_path}")
    tx_header = pd.read_csv(tx_path, nrows=0).columns.tolist()
    required = {"TransactionID", "isFraud", "TransactionDT", "TransactionAmt", "ProductCD"}
    missing = required - set(tx_header)
    if missing:
        raise ValueError(f"IEEE-CIS training file missing required columns: {sorted(missing)}")
    tx_columns = [column for column in IEEE_CIS_TRANSACTION_COLUMNS if column in tx_header]
    tx = pd.read_csv(tx_path, usecols=tx_columns, nrows=sample)
    identity = None
    identity_columns: list[str] = []
    if id_path.is_file():
        identity_header = pd.read_csv(id_path, nrows=0).columns.tolist()
        if "TransactionID" not in identity_header:
            raise ValueError("IEEE-CIS identity file is missing TransactionID")
        identity_columns = [
            column for column in IEEE_CIS_IDENTITY_COLUMNS if column in identity_header
        ]
        identity = pd.read_csv(id_path, usecols=identity_columns)
    elif sample is None:
        raise FileNotFoundError(f"Expected IEEE-CIS identity file: {id_path}")

    report = quality.QualityReport(dataset="ieee_cis", input_rows=len(tx))
    report.checks["source_transaction_file"] = tx_path.name
    report.checks["source_identity_file"] = id_path.name if identity is not None else None
    report.checks["selected_transaction_columns"] = tx_columns
    report.checks["test_split_excluded"] = True
    report.checks["columns_present"] = sorted(tx.columns.tolist())
    report.checks["identity_rows"] = 0 if identity is None else len(identity)
    tx_time = pd.to_numeric(tx["TransactionDT"], errors="coerce")
    tx_amount = pd.to_numeric(tx["TransactionAmt"], errors="coerce")
    tx_label = pd.to_numeric(tx["isFraud"], errors="coerce")
    valid_mask = (
        tx["TransactionID"].notna()
        & ~tx["TransactionID"].duplicated(keep=False)
        & tx_time.notna()
        & tx_time.ge(0)
        & tx_amount.notna()
        & tx_amount.ge(0)
        & tx_label.isin([0, 1])
    )
    invalid = tx.loc[~valid_mask].copy()
    if len(invalid):
        invalid["_reject_reason"] = "invalid_id_time_or_amount"
        rejected_path = get_settings().report_dir / "data_quality" / "ieee_cis_rejected.parquet"
        rejected_path.parent.mkdir(parents=True, exist_ok=True)
        invalid.to_parquet(rejected_path, index=False)
        report.rejected_path = str(rejected_path)
    valid_tx = tx.loc[valid_mask].copy()
    valid_tx["isFraud"] = tx_label.loc[valid_mask].astype("int8")
    report.valid_rows = len(valid_tx)
    report.rejected_rows = len(invalid)
    report.checks["unique_transaction_id"] = bool(valid_tx.TransactionID.is_unique)
    report.checks["nonnegative_numeric_time_and_amount"] = True
    if identity is not None and identity["TransactionID"].duplicated().any():
        report.checks["identity_duplicate_keys_dropped"] = int(
            identity.TransactionID.duplicated().sum()
        )
        identity = identity.drop_duplicates("TransactionID", keep="first")
    if identity is not None:
        report.checks["identity_match_fraction"] = float(
            valid_tx["TransactionID"].isin(identity["TransactionID"]).mean()
        )
    if valid_tx.empty:
        raise ValueError("IEEE-CIS validation rejected all transaction rows")
    canonical = ieee_cis.adapt_ieee_cis(valid_tx, identity)
    out = interim_dir / "ieee-cis" / "transactions.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    canonical.to_parquet(out, index=False)
    report.save(get_settings().report_dir / "data_quality" / "ieee_cis_quality.json")
    log.info("Wrote %d canonical rows → %s", len(canonical), out)

    manifest = Manifest(
        dataset="ieee_cis",
        config={
            "split": "train",
            "sample_rows": sample,
            "selected_transaction_columns": tx_columns,
            "identity_columns": identity_columns,
            "test_split_excluded": True,
        },
    )
    source_files = [(tx_path, len(tx))]
    if identity is not None:
        source_files.append((id_path, len(identity)))
    for path, rows in source_files:
        manifest.add(
            DatasetRecord(
                name=path.name,
                source="Kaggle IEEE-CIS Fraud Detection competition",
                raw_path=str(path),
                sha256=sha256_file(path),
                bytes=path.stat().st_size,
                rows=rows,
            )
        )
    manifest.save(out.parent / "manifest.json")


def ingest_synthetic(data_dir: Path, seed: int = 42) -> None:
    from fraud_platform.data.generators.fraud_ring import RingGenConfig, generate, save

    gen = generate(RingGenConfig(seed=seed))
    out_dir = data_dir / "synthetic"
    tx_path, ac_path = save(gen, str(out_dir))
    # also copy into interim layout for uniform pipeline access
    interim = data_dir / "interim" / "synthetic"
    interim.mkdir(parents=True, exist_ok=True)
    gen.transactions.to_parquet(interim / "transactions.parquet", index=False)
    gen.accounts.to_parquet(interim / "accounts.parquet", index=False)
    manifest = Manifest(dataset="synthetic", config={"seed": seed, "generator": "fraud_ring_v1"})
    for path, rows in ((Path(tx_path), len(gen.transactions)), (Path(ac_path), len(gen.accounts))):
        manifest.add(
            DatasetRecord(
                name=path.name,
                source="controlled_synthetic_generator",
                raw_path=str(path),
                sha256=sha256_file(path),
                bytes=path.stat().st_size,
                rows=rows,
                retrieved_at=f"synthetic-seed-{seed}",
            )
        )
    manifest.save(out_dir / "manifest.json")
    log.info(
        "Synthetic: %d transactions, %d accounts → %s",
        len(gen.transactions),
        len(gen.accounts),
        tx_path,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--dataset", required=True, choices=["paysim", "ulb", "ieee-cis", "synthetic"]
    )
    parser.add_argument("--sample", type=int, default=None, help="Read only N rows (dev/testing)")
    args = parser.parse_args()
    setup_logging()
    settings = get_settings()

    if args.dataset == "synthetic":
        ingest_synthetic(settings.data_dir, settings.random_seed)
        return

    raw_dataset_name = "ieee_cis" if args.dataset == "ieee-cis" else args.dataset
    raw_dir = settings.data_dir / "raw" / raw_dataset_name
    interim_dir = settings.data_dir / "interim"
    interim_dir.mkdir(parents=True, exist_ok=True)

    if args.dataset == "paysim":
        ingest_paysim(raw_dir, interim_dir, args.sample)
    elif args.dataset == "ulb":
        ingest_ulb(raw_dir, interim_dir)
    elif args.dataset == "ieee-cis":
        ingest_ieee_cis(raw_dir, interim_dir, args.sample)


if __name__ == "__main__":
    main()
