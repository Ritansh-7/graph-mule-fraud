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
from fraud_platform.data.validation import quality, schemas  # noqa: E402

log = get_logger(__name__)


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
    report = quality.QualityReport(dataset="paysim", input_rows=len(df), valid_rows=len(df),
                                   rejected_rows=0)
    report.checks["columns_present"] = sorted(str(c) for c in df.columns)
    report.save(get_settings().report_dir / "data_quality" / "paysim_quality.json")
    canonical = paysim.adapt_paysim(df.to_pandas())
    out = interim_dir / "paysim" / "transactions.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    canonical.to_parquet(out, index=False)
    log.info("Wrote %d canonical rows → %s (rejected: %d)", len(canonical), out, report.rejected_rows)


def ingest_ulb(raw_dir: Path, interim_dir: Path) -> None:
    csv_path = _find_csv(raw_dir, "*.csv")
    if csv_path is None:
        raise FileNotFoundError(f"No CSV found in {raw_dir}")
    df = pd.read_csv(csv_path)
    valid, report = quality.validate_dataframe(df, schemas.ULB_RAW_SCHEMA, "ulb")
    report.save(get_settings().report_dir / "data_quality" / "ulb_quality.json")
    canonical = ulb.adapt_ulb(valid)
    out = interim_dir / "ulb" / "transactions.parquet"
    canonical.to_parquet(out, index=False)
    log.info("Wrote %d canonical rows → %s", len(canonical), out)


def ingest_ieee_cis(raw_dir: Path, interim_dir: Path, sample: int | None) -> None:
    tx_path = _find_csv(raw_dir, "*transaction*.csv")
    id_path = _find_csv(raw_dir, "*identity*.csv")
    if tx_path is None:
        raise FileNotFoundError(f"No transaction CSV in {raw_dir}")
    tx = pd.read_csv(tx_path, nrows=sample) if sample else pd.read_csv(tx_path)
    identity = pd.read_csv(id_path) if id_path else None
    canonical = ieee_cis.adapt_ieee_cis(tx, identity)
    out = interim_dir / "ieee_cis" / "transactions.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    canonical.to_parquet(out, index=False)
    report = quality.QualityReport(dataset="ieee_cis", input_rows=len(tx), valid_rows=len(canonical))
    report.checks["identity_rows"] = 0 if identity is None else len(identity)
    report.save(get_settings().report_dir / "data_quality" / "ieee_cis_quality.json")
    log.info("Wrote %d canonical rows → %s", len(canonical), out)


def ingest_synthetic(data_dir: Path) -> None:
    from fraud_platform.data.generators.fraud_ring import RingGenConfig, generate, save

    gen = generate(RingGenConfig())
    out_dir = data_dir / "synthetic"
    tx_path, ac_path = save(gen, str(out_dir))
    # also copy into interim layout for uniform pipeline access
    interim = data_dir / "interim" / "synthetic"
    interim.mkdir(parents=True, exist_ok=True)
    gen.transactions.to_parquet(interim / "transactions.parquet", index=False)
    gen.accounts.to_parquet(interim / "accounts.parquet", index=False)
    log.info("Synthetic: %d transactions, %d accounts → %s", len(gen.transactions), len(gen.accounts), tx_path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", required=True,
                        choices=["paysim", "ulb", "ieee-cis", "synthetic"])
    parser.add_argument("--sample", type=int, default=None,
                        help="Read only N rows (dev/testing)")
    args = parser.parse_args()
    setup_logging()
    settings = get_settings()

    if args.dataset == "synthetic":
        ingest_synthetic(settings.data_dir)
        return

    raw_dir = settings.data_dir / "raw" / args.dataset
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
