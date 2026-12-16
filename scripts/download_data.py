"""Download datasets via the Kaggle API into data/raw/<dataset>/.

Requires ~/.kaggle/kaggle.json (Kaggle → Settings → API → Create New Token).
IEEE-CIS additionally requires accepting competition rules on kaggle.com.

Usage:
    python scripts/download_data.py --dataset paysim
    python scripts/download_data.py --dataset ieee-cis
    python scripts/download_data.py --dataset ulb-creditcardfraud
    python scripts/download_data.py --all
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fraud_platform.common.config import get_settings  # noqa: E402
from fraud_platform.common.logging import get_logger, setup_logging  # noqa: E402
from fraud_platform.data.storage.manifest import DatasetRecord, Manifest, sha256_file  # noqa: E402

log = get_logger(__name__)

DATASETS = {
    "paysim": "ealaxi/paysim1",
    "ieee-cis": "competitions/ieee-fraud-detection",  # needs terms accepted
    "ulb": "mlg-ulb/creditcardfraud",
}


def download(dataset: str, raw_root: Path) -> Manifest:
    from kaggle.api.kaggle_api_extended import KaggleApi

    slug = DATASETS[dataset]
    out_dir = raw_root / dataset
    out_dir.mkdir(parents=True, exist_ok=True)

    api = KaggleApi()
    api.authenticate()
    log.info("Downloading %s → %s", slug, out_dir)
    if dataset == "ieee-cis":
        # competition datasets use a different endpoint
        api.competition_download_files("ieee-fraud-detection", path=str(out_dir), force=False)
        for archive in out_dir.glob("*.zip"):
            with zipfile.ZipFile(archive) as zipped:
                root = out_dir.resolve()
                for member in zipped.infolist():
                    target = (out_dir / member.filename).resolve()
                    if target != root and root not in target.parents:
                        raise ValueError(f"Unsafe path in competition archive: {member.filename}")
                zipped.extractall(out_dir)
    else:
        api.dataset_download_files(slug, path=str(out_dir), unzip=True, force=False)

    manifest = Manifest(dataset=dataset)
    for f in sorted(out_dir.iterdir()):
        if f.is_file():
            manifest.add(
                DatasetRecord(
                    name=f.name,
                    source=slug,
                    raw_path=str(f),
                    sha256=sha256_file(f),
                    bytes=f.stat().st_size,
                )
            )
            log.info(
                "  %s (%d bytes, sha256 %.12s…)",
                f.name,
                f.stat().st_size,
                manifest.records[-1].sha256,
            )
    manifest_path = out_dir / "manifest.json"
    manifest.save(manifest_path)
    log.info("Manifest written to %s", manifest_path)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", choices=[*DATASETS, "all"], default="all")
    args = parser.parse_args()
    setup_logging()
    settings = get_settings()
    raw_root = settings.data_dir / "raw"

    targets = list(DATASETS) if args.dataset == "all" else [args.dataset]
    for ds in targets:
        try:
            download(ds, raw_root)
        except Exception as exc:  # noqa: BLE001 - report and continue other datasets
            log.error("Failed to download %s: %s", ds, exc)
            if ds == "ieee-cis":
                log.error(
                    "IEEE-CIS requires accepting competition rules at "
                    "https://www.kaggle.com/competitions/ieee-fraud-detection while logged in."
                )


if __name__ == "__main__":
    main()
