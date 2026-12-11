"""Tests for data adapters, validation, ingestion, and the synthetic generator."""

from __future__ import annotations

import pandas as pd

from fraud_platform.data.adapters import paysim, ulb
from fraud_platform.data.generators.fraud_ring import RingGenConfig, generate
from fraud_platform.data.ingestion.csv_ingest import csv_to_parquet
from fraud_platform.data.storage.manifest import DatasetRecord, Manifest, sha256_file
from fraud_platform.data.validation import quality, schemas


def _paysim_fixture() -> pd.DataFrame:
    cols = [
        "step", "type", "amount", "nameOrig", "oldbalanceOrg", "newbalanceOrig",
        "nameDest", "oldbalanceDest", "newbalanceDest", "isFraud", "isFlaggedFraud",
    ]
    rows = [
        [1, "TRANSFER", 100.0, "C123", 1000.0, 900.0, "C456", 500.0, 600.0, 0, 0],
        [2, "PAYMENT", 50.0, "C789", 200.0, 150.0, "M999", 0.0, 50.0, 1, 0],
    ]
    return pd.DataFrame(rows, columns=cols)


def test_paysim_adapter_namespacing_and_labels():
    out = paysim.adapt_paysim(_paysim_fixture())
    assert list(out.columns)[:9] == [
        "transaction_id", "source_dataset", "event_time", "amount",
        "currency", "tx_type", "source_account", "dest_account", "attributes",
    ]
    assert out.loc[0, "source_account"] == "acct:C123"
    assert out.loc[0, "dest_account"] == "acct:C456"
    assert out.loc[1, "dest_account"] == "merchant:M999"  # M-prefix → merchant
    assert out.loc[1, "label_fraud"]
    assert "isFlaggedFraud" not in out.columns  # leakage field dropped
    # deterministic ids
    out2 = paysim.adapt_paysim(_paysim_fixture())
    assert out["transaction_id"].equals(out2["transaction_id"])


def test_ulb_adapter_no_accounts():
    raw = pd.DataFrame(
        {
            "Time": [0.0, 1.0],
            "Amount": [10.0, 20.0],
            "Class": [0, 1],
            **{f"V{i}": [0.0, 0.0] for i in range(1, 29)},
        }
    )
    out = ulb.adapt_ulb(raw)
    assert out["source_account"].isna().all()
    assert out.loc[1, "label_fraud"]
    assert out.loc[0, "attributes"]["V1"] == 0.0


def test_quality_validation_rejects_bad_rows(tmp_path):
    df = _paysim_fixture()
    df.loc[1, "amount"] = -5.0  # invalid
    valid, report = quality.validate_dataframe(
        df, schemas.PAYSIM_RAW_SCHEMA, "paysim",
        rejected_out=tmp_path / "rej.parquet",
    )
    assert report.input_rows == 2
    assert report.valid_rows + report.rejected_rows == 2
    assert report.rejected_rows >= 1
    assert report.rejected_path is not None


def test_synthetic_generator_deterministic_and_labeled():
    cfg = RingGenConfig(seed=7, n_background_accounts=50, n_background_tx=200,
                        n_rings=3, tx_per_scenario=30, merchants=5, devices=10)
    a = generate(cfg)
    b = generate(cfg)
    pd.testing.assert_frame_equal(a.transactions, b.transactions)
    assert a.transactions["transaction_id"].is_unique
    assert a.accounts["account_id"].is_unique
    mules = a.accounts[a.accounts["is_mule_account"]]
    assert len(mules) > 0
    assert mules["fraud_ring_id"].notna().all()
    # lookalike communities have no ring labels
    look = a.accounts[a.accounts["scenario_id"] == "lookalike"]
    assert look["fraud_ring_id"].isna().all()
    assert (look["is_mule_account"] == False).all()  # noqa: E712


def test_csv_to_parquet_roundtrip(tmp_path):
    csv_path = tmp_path / "in.csv"
    pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]}).to_csv(csv_path, index=False)
    out, n = csv_to_parquet(csv_path, tmp_path / "out.parquet", chunk_size=2)
    assert n == 3
    back = pd.read_parquet(out)
    assert len(back) == 3 and list(back.columns) == ["a", "b"]


def test_manifest_checksum(tmp_path):
    f = tmp_path / "f.bin"
    f.write_bytes(b"hello")
    rec = DatasetRecord(name="f", source="test", raw_path=str(f),
                        sha256=sha256_file(f), bytes=f.stat().st_size)
    m = Manifest(dataset="t")
    m.add(rec)
    path = m.save(tmp_path / "manifest.json")
    loaded = Manifest.load(path)
    assert loaded.records[0].sha256 == rec.sha256
    assert loaded.records[0].bytes == 5
