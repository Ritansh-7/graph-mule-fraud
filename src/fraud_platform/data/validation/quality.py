"""Data-quality checks and reporting.

Validation never silently drops rows: every rejected row is written to a
rejected-rows parquet along with the reason, and a summary report is produced.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
import pandera.pandas as pa


@dataclass
class QualityReport:
    dataset: str
    input_rows: int = 0
    valid_rows: int = 0
    rejected_rows: int = 0
    checks: dict = field(default_factory=dict)
    rejected_path: str | None = None

    @property
    def reject_rate(self) -> float:
        return self.rejected_rows / self.input_rows if self.input_rows else 0.0

    def to_dict(self) -> dict:
        return {
            "dataset": self.dataset,
            "input_rows": self.input_rows,
            "valid_rows": self.valid_rows,
            "rejected_rows": self.rejected_rows,
            "reject_rate": round(self.reject_rate, 6),
            "checks": self.checks,
            "rejected_path": self.rejected_path,
        }

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return p


def _row_level_mask(df: pd.DataFrame, schema: pa.DataFrameSchema) -> tuple[pd.Series, int, bool]:
    """Boolean mask of rows failing schema checks (coerce-safe)."""
    try:
        schema.validate(df, lazy=True)
        return pd.Series(False, index=df.index), 0, True
    except pa.errors.SchemaErrors as exc:
        failure_cases = exc.failure_cases
        bad_idx = set()
        if "index" in failure_cases.columns:
            for idx in failure_cases["index"].dropna().unique():
                try:
                    bad_idx.add(int(idx))
                except (TypeError, ValueError):
                    continue
        if bad_idx:
            return df.index.isin(bad_idx), len(failure_cases), False
        # Dataset-level issues (for example missing required columns) cannot be
        # safely assigned to individual rows, so fail closed for this frame.
        return pd.Series(True, index=df.index), len(failure_cases), False
    except pa.errors.SchemaError:
        return pd.Series(True, index=df.index), 1, False


def validate_dataframe(
    df: pd.DataFrame,
    schema: pa.DataFrameSchema,
    dataset: str,
    rejected_out: str | Path | None = None,
) -> tuple[pd.DataFrame, QualityReport]:
    """Validate df against schema; return (valid_df, report).

    Rejected rows are preserved with a `_reject_reason` column.
    """
    report = QualityReport(dataset=dataset, input_rows=len(df))
    report.checks["columns_present"] = sorted(str(c) for c in df.columns.tolist())
    report.checks["dtypes"] = {c: str(t) for c, t in df.dtypes.items()}

    mask, schema_failure_cases, schema_valid = _row_level_mask(df, schema)
    report.checks["schema_valid"] = schema_valid
    report.checks["schema_failure_cases"] = schema_failure_cases
    rejected_idx: set = set()
    rejected_parts: list[pd.DataFrame] = []
    if mask.any():
        bad = df.index[mask]
        rejected_idx.update(bad)
        rejected_parts.append(df.loc[mask].assign(_reject_reason="schema_check_failed"))
    valid = df.loc[~df.index.isin(rejected_idx)].copy()

    # Semantic checks beyond pandera
    if "amount" in df.columns:
        neg = df["amount"] < 0
        report.checks["negative_amount_rows"] = int(neg.sum())
        new_bad = [i for i in df.index[neg] if i not in rejected_idx]
        if new_bad:
            rejected_idx.update(new_bad)
            rejected_parts.append(df.loc[new_bad].assign(_reject_reason="negative_amount"))
            valid = valid.drop(index=new_bad)

    rejected = pd.concat(rejected_parts) if rejected_parts else df.iloc[0:0].copy()
    report.valid_rows = len(valid)
    report.rejected_rows = len(rejected)

    if rejected_out and len(rejected):
        p = Path(rejected_out)
        p.parent.mkdir(parents=True, exist_ok=True)
        rejected.to_parquet(p, index=False)
        report.rejected_path = str(p)

    return valid, report
