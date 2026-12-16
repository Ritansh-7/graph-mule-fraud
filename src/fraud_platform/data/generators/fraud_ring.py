"""Deterministic synthetic fraud-ring transaction generator.

Produces two artifacts:

1. `transactions` — canonical-schema transaction rows including ground-truth
   columns (`is_fraud_transaction` → label_fraud, `is_mule_account`,
   `fraud_ring_id`, `entity_role`, `scenario_id`).
2. `accounts` — one row per account with ground-truth role labels.

Scenarios implemented (spec Dataset D):
  1. fan_in      — many accounts → one common mule
  2. fan_out     — one mule → many accounts
  3. shared_device — accounts sharing a device attribute
  4. chain       — multi-hop transfer through intermediates
  5. community   — coordinated ring with internal + external flows
  6. lookalike   — legitimate community with similar structure (negatives)
  7. background  — normal customer-merchant activity noise

Everything is seeded; identical seeds → identical output.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class RingGenConfig:
    seed: int = 42
    n_background_accounts: int = 400
    n_background_tx: int = 8_000
    n_rings: int = 12
    ring_size: tuple[int, int] = (4, 8)  # mules per ring
    tx_per_scenario: int = 300
    merchants: int = 25
    devices: int = 60
    step_max: int = 720  # simulation horizon (hours)


@dataclass
class GeneratedData:
    transactions: pd.DataFrame
    accounts: pd.DataFrame
    scenario_counts: dict = field(default_factory=dict)


def _account_id(prefix: str, i: int) -> str:
    return f"{prefix}{i:06d}"


def generate(cfg: RingGenConfig | None = None) -> GeneratedData:
    cfg = cfg or RingGenConfig()
    rng = np.random.default_rng(cfg.seed)

    tx_rows: list[dict] = []
    acct_rows: list[dict] = []
    txn_counter = 0

    def next_txn_id() -> str:
        nonlocal txn_counter
        txn_counter += 1
        return f"syn:txn{txn_counter:08d}"

    def add_tx(
        src: str,
        dst: str,
        amount: float,
        step: int,
        *,
        fraud: bool = False,
        mule_src: bool = False,
        mule_dst: bool = False,
        ring: str | None = None,
        role_src: str = "customer",
        role_dst: str = "customer",
        scenario: str,
        device: str | None = None,
        tx_type: str = "TRANSFER",
    ) -> None:
        tx_rows.append(
            {
                "transaction_id": next_txn_id(),
                "source_dataset": "synthetic",
                "event_time": float(step),
                "amount": float(amount),
                "currency": "USD",
                "tx_type": tx_type,
                "source_account": src,
                "dest_account": dst,
                "attributes": {
                    **({"device": device} if device else {}),
                    "entity_role_source": role_src,
                    "entity_role_destination": role_dst,
                },
                "label_fraud": fraud,
                "is_fraud_transaction": fraud,
                "label_mule": None,  # account-level, filled in accounts table
                "fraud_ring_id": ring,
                "entity_role": None,
                "scenario_id": scenario,
                "is_simulated": True,
            }
        )

    def register_account(acct: str, role: str, ring: str | None, scenario: str, mule: bool) -> None:
        if acct in {a["account_id"] for a in acct_rows}:
            return
        acct_rows.append(
            {
                "account_id": acct,
                "is_mule_account": mule,
                "fraud_ring_id": ring,
                "entity_role": role,
                "scenario_id": scenario,
            }
        )

    merchants = [_account_id("M", i) for i in range(cfg.merchants)]
    devices = [f"dev-{i:04d}" for i in range(cfg.devices)]
    for m in merchants:
        register_account(m, "merchant", None, "background", False)

    # ---- background legitimate activity ----
    customers = [_account_id("C", i) for i in range(cfg.n_background_accounts)]
    customer_birth = {customer: int(rng.integers(0, cfg.step_max)) for customer in customers}
    for c in customers:
        register_account(c, "customer", None, "background", False)
    scenario_counts = {"background": 0}
    for _ in range(cfg.n_background_tx):
        src, dst = rng.choice(customers + merchants, size=2, replace=False)
        earliest = max(customer_birth.get(str(src), 0), customer_birth.get(str(dst), 0))
        step = int(rng.integers(earliest, cfg.step_max))
        amount = float(rng.lognormal(mean=5.0, sigma=1.0))
        add_tx(src, dst, amount, step, scenario="background", device=str(rng.choice(devices)))
        scenario_counts["background"] += 1

    # ---- fraud rings ----
    ring_scenarios = ["fan_in", "fan_out", "shared_device", "chain", "community"]
    for ring_idx in range(cfg.n_rings):
        scenario = ring_scenarios[ring_idx % len(ring_scenarios)]
        ring_id = f"ring-{ring_idx:03d}"
        size = int(rng.integers(cfg.ring_size[0], cfg.ring_size[1] + 1))
        mules = [_account_id(f"R{ring_idx}M", i) for i in range(size)]
        initiators = [_account_id(f"R{ring_idx}I", i) for i in range(max(2, size // 2))]
        destinations = [_account_id(f"R{ring_idx}D", i) for i in range(max(2, size // 2))]
        shared_dev = str(rng.choice(devices))
        # Spread rings over the observation horizon for chronological holdouts.
        base_step = int(ring_idx * cfg.step_max / max(cfg.n_rings - 1, 1))

        for a in initiators:
            register_account(a, "fraud_initiator", ring_id, scenario, False)
        for a in mules:
            register_account(a, "mule", ring_id, scenario, True)
        for a in destinations:
            register_account(a, "destination", ring_id, scenario, False)

        if scenario == "fan_in":
            # many accounts funnel into each mule
            for m in mules:
                for _ in range(cfg.tx_per_scenario // size + 1):
                    src = str(rng.choice(customers + initiators))
                    add_tx(
                        src,
                        m,
                        float(rng.lognormal(6.5, 0.6)),
                        base_step + int(rng.integers(0, 48)),
                        fraud=rng.random() < 0.5,
                        mule_dst=True,
                        ring=ring_id,
                        role_src="customer",
                        role_dst="mule",
                        scenario=scenario,
                        device=shared_dev if rng.random() < 0.7 else None,
                    )
        elif scenario == "fan_out":
            # each mule redistributes to many accounts
            for m in mules:
                for _ in range(cfg.tx_per_scenario // size + 1):
                    dst = str(rng.choice(customers + destinations))
                    add_tx(
                        m,
                        dst,
                        float(rng.lognormal(6.0, 0.7)),
                        base_step + int(rng.integers(0, 48)),
                        fraud=True,
                        mule_src=True,
                        ring=ring_id,
                        role_src="mule",
                        role_dst="customer",
                        scenario=scenario,
                        device=shared_dev if rng.random() < 0.7 else None,
                    )
        elif scenario == "shared_device":
            # mule cluster sharing one device, moderate transfers
            for i, m in enumerate(mules):
                peer = mules[(i + 1) % len(mules)]
                add_tx(
                    m,
                    peer,
                    float(rng.lognormal(5.5, 0.5)),
                    base_step + int(rng.integers(0, 72)),
                    fraud=rng.random() < 0.6,
                    mule_src=True,
                    mule_dst=True,
                    ring=ring_id,
                    role_src="mule",
                    role_dst="mule",
                    scenario=scenario,
                    device=shared_dev,
                )
                for _ in range(2):
                    src = str(rng.choice(initiators))
                    add_tx(
                        src,
                        m,
                        float(rng.lognormal(6.0, 0.5)),
                        base_step + int(rng.integers(0, 72)),
                        fraud=True,
                        ring=ring_id,
                        role_src="fraud_initiator",
                        role_dst="mule",
                        scenario=scenario,
                        device=shared_dev,
                    )
        elif scenario == "chain":
            # multi-hop: initiator → mule1 → mule2 → destination
            for i in range(len(mules) - 1):
                a, b = mules[i], mules[i + 1]
                for _ in range(3):
                    add_tx(
                        a,
                        b,
                        float(rng.lognormal(6.2, 0.5)),
                        base_step + i * 6 + int(rng.integers(0, 6)),
                        fraud=True,
                        mule_src=True,
                        mule_dst=True,
                        ring=ring_id,
                        role_src="mule",
                        role_dst="mule",
                        scenario=scenario,
                        device=shared_dev if rng.random() < 0.5 else None,
                    )
            for a in initiators[:2]:
                add_tx(
                    a,
                    mules[0],
                    float(rng.lognormal(6.5, 0.4)),
                    base_step,
                    fraud=True,
                    ring=ring_id,
                    role_src="fraud_initiator",
                    role_dst="mule",
                    scenario=scenario,
                    device=shared_dev,
                )
            for d in destinations[:2]:
                add_tx(
                    mules[-1],
                    d,
                    float(rng.lognormal(6.3, 0.4)),
                    base_step + (len(mules) - 1) * 6 + 3,
                    fraud=True,
                    mule_src=True,
                    ring=ring_id,
                    role_src="mule",
                    role_dst="destination",
                    scenario=scenario,
                    device=shared_dev,
                )
        elif scenario == "community":
            # dense internal ring + external feeds
            all_ring = initiators + mules + destinations
            for _ in range(cfg.tx_per_scenario // 2):
                a, b = rng.choice(all_ring, size=2, replace=False)
                add_tx(
                    a,
                    b,
                    float(rng.lognormal(5.8, 0.6)),
                    base_step + int(rng.integers(0, 96)),
                    fraud=rng.random() < 0.5,
                    ring=ring_id,
                    role_src="ring_member",
                    role_dst="ring_member",
                    scenario=scenario,
                    device=shared_dev if rng.random() < 0.6 else None,
                )
            for a in initiators:
                for _ in range(2):
                    src = str(rng.choice(customers))
                    add_tx(
                        src,
                        a,
                        float(rng.lognormal(6.0, 0.5)),
                        base_step + int(rng.integers(0, 96)),
                        fraud=rng.random() < 0.4,
                        ring=ring_id,
                        role_src="customer",
                        role_dst="fraud_initiator",
                        scenario=scenario,
                        device=shared_dev,
                    )

        scenario_counts[scenario] = scenario_counts.get(scenario, 0) + 1

    # ---- look-alike legitimate communities (hard negatives) ----
    for g in range(4):
        members = [_account_id(f"G{g}", i) for i in range(6)]
        gdev = str(rng.choice(devices))
        for m in members:
            register_account(m, "customer", None, "lookalike", False)
        for _ in range(40):
            a, b = rng.choice(members, size=2, replace=False)
            add_tx(
                a,
                b,
                float(rng.lognormal(5.5, 0.5)),
                int(rng.integers(0, cfg.step_max)),
                fraud=False,
                scenario="lookalike",
                device=gdev,
            )
        scenario_counts["lookalike"] = scenario_counts.get("lookalike", 0) + 1

    transactions = pd.DataFrame(tx_rows)
    accounts = pd.DataFrame(acct_rows).drop_duplicates("account_id")
    return GeneratedData(
        transactions=transactions, accounts=accounts, scenario_counts=scenario_counts
    )


def save(data: GeneratedData, out_dir: str) -> tuple[str, str]:
    """Write transactions + accounts parquet; returns paths."""
    from pathlib import Path

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tx_path = out / "synthetic_transactions.parquet"
    ac_path = out / "synthetic_accounts.parquet"
    data.transactions.to_parquet(tx_path, index=False)
    data.accounts.to_parquet(ac_path, index=False)
    return str(tx_path), str(ac_path)
