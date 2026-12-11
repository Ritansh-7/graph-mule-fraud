"""Adapter protocol shared by all dataset adapters."""

from __future__ import annotations

from typing import Protocol

import pandas as pd


class DatasetAdapter(Protocol):
    """Transforms one source dataset into canonical transaction rows."""

    name: str

    def adapt(self, raw: pd.DataFrame) -> pd.DataFrame:
        """Return a DataFrame with the canonical transaction columns."""
        ...
