"""Chunked CSV ingestion → Parquet (memory-safe for multi-million-row files)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def csv_to_parquet(
    csv_path: str | Path,
    out_path: str | Path,
    *,
    chunk_size: int = 200_000,
    dtypes: dict[str, str] | None = None,
    parse_dates: list[str] | None = None,
) -> tuple[Path, int]:
    """Convert CSV to Parquet in chunks. Returns (out_path, total_rows).

    Reads row-count first for progress; writes a single parquet via pyarrow
    streaming through pandas chunks (row groups preserved).
    """
    csv_path = Path(csv_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    import pyarrow as pa
    import pyarrow.parquet as pq

    reader = pd.read_csv(csv_path, chunksize=chunk_size, dtype=dtypes, parse_dates=parse_dates)
    total = 0
    writer = None
    for chunk in reader:
        total += len(chunk)
        table = pa.Table.from_pandas(chunk, preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(out_path, table.schema, compression="snappy")
        writer.write_table(table)
    if writer is None:
        # empty file → write empty parquet with header
        empty = pd.read_csv(csv_path, nrows=0)
        empty.to_parquet(out_path, index=False)
        return out_path, 0
    writer.close()
    return out_path, total


def count_csv_rows(path: str | Path) -> int:
    """Fast row count via pyarrow CSV reader metadata where possible."""
    import pyarrow.csv as pacsv

    try:
        return pacsv.open_csv(str(path)).num_rows
    except Exception:
        # fallback: line count minus header
        with Path(path).open("rb") as fh:
            return max(sum(1 for _ in fh) - 1, 0)
