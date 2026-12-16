"""Generate the synthetic fraud-ring dataset (deterministic, seeded)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fraud_platform.common.config import get_settings  # noqa: E402
from fraud_platform.common.logging import get_logger, setup_logging  # noqa: E402
from fraud_platform.data.generators.fraud_ring import RingGenConfig, generate, save  # noqa: E402

log = get_logger(__name__)


def main() -> None:
    setup_logging()
    settings = get_settings()
    cfg = RingGenConfig(seed=settings.random_seed)
    data = generate(cfg)
    tx_path, ac_path = save(data, str(settings.data_dir / "synthetic"))
    log.info("scenario distribution: %s", data.scenario_counts)
    log.info("transactions → %s", tx_path)
    log.info("accounts     → %s", ac_path)
    print(f"transactions: {len(data.transactions)}  accounts: {len(data.accounts)}")
    print(
        f"fraud tx: {int(data.transactions['label_fraud'].sum())}  "
        f"mule accounts: {int(data.accounts['is_mule_account'].sum())}  "
        f"rings: {data.accounts['fraud_ring_id'].nunique() - 1}"
    )


if __name__ == "__main__":
    main()
