"""Local model registry with gated promotion and one-step rollback."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path


class LocalModelRegistry:
    """Filesystem registry; MLflow remains the experiment and artifact backend."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def register(
        self, name: str, version: str, artifact: Path, metrics: dict, *, minimum_pr_auc: float = 0.0
    ) -> Path:
        if not artifact.exists():
            raise FileNotFoundError(artifact)
        pr_auc = float(metrics.get("pr_auc", 0))
        candidate = self.root / name / version
        if candidate.exists():
            raise FileExistsError(f"model version is immutable and already exists: {candidate}")
        candidate.mkdir(parents=True, exist_ok=True)
        target = candidate / artifact.name
        shutil.copy2(artifact, target)
        metadata = {
            "name": name,
            "version": version,
            "artifact": target.name,
            "artifact_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            "metrics": metrics,
            "minimum_pr_auc": float(minimum_pr_auc),
            "eligible": pr_auc >= minimum_pr_auc,
            "registered_at": datetime.now(UTC).isoformat(),
        }
        (candidate / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        return candidate

    def promote(self, name: str, version: str, *, minimum_pr_auc: float | None = None) -> None:
        candidate = self.root / name / version / "metadata.json"
        if not candidate.exists():
            raise FileNotFoundError(candidate)
        metadata = json.loads(candidate.read_text(encoding="utf-8"))
        if not metadata.get("eligible"):
            raise ValueError("candidate did not meet the configured validation gate")
        if (
            minimum_pr_auc is not None
            and float(metadata["metrics"].get("pr_auc", 0)) < minimum_pr_auc
        ):
            raise ValueError("candidate does not meet the promotion PR-AUC criterion")
        artifact = candidate.parent / metadata["artifact"]
        if hashlib.sha256(artifact.read_bytes()).hexdigest() != metadata.get("artifact_sha256"):
            raise ValueError("candidate artifact integrity check failed")
        pointer = self.root / name / "production.json"
        previous = json.loads(pointer.read_text(encoding="utf-8")) if pointer.exists() else None
        promoted = {
            "version": version,
            "previous": previous,
            "promoted_at": datetime.now(UTC).isoformat(),
        }
        pointer.write_text(json.dumps(promoted, indent=2), encoding="utf-8")

    def rollback(self, name: str) -> str:
        pointer = self.root / name / "production.json"
        if not pointer.exists():
            raise FileNotFoundError(pointer)
        current = json.loads(pointer.read_text(encoding="utf-8"))
        previous = current.get("previous")
        if not previous:
            raise ValueError("no previous promoted version to roll back to")
        pointer.write_text(json.dumps(previous, indent=2), encoding="utf-8")
        return str(previous["version"])
