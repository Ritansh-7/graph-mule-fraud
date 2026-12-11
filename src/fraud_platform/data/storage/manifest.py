"""Dataset manifests: provenance, checksums, reproducibility records."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path


def sha256_file(path: str | Path, chunk_size: int = 1 << 20) -> str:
    """Streaming SHA-256 of a file."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass
class DatasetRecord:
    name: str
    source: str
    raw_path: str
    sha256: str
    bytes: int
    rows: int | None = None
    retrieved_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    notes: str = ""


@dataclass
class Manifest:
    dataset: str
    version: str = "1"
    records: list[DatasetRecord] = field(default_factory=list)
    config: dict = field(default_factory=dict)

    def add(self, rec: DatasetRecord) -> None:
        self.records = [r for r in self.records if r.name != rec.name]
        self.records.append(rec)

    def to_dict(self) -> dict:
        return asdict(self)

    def save(self, path: str | Path) -> Path:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return p

    @classmethod
    def load(cls, path: str | Path) -> Manifest:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        recs = [DatasetRecord(**r) for r in data.pop("records", [])]
        return cls(records=recs, **data)
