"""Register, promote, and roll back local model versions."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fraud_platform.common.config import get_settings
from fraud_platform.models.registry import LocalModelRegistry


def main() -> None:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    register = sub.add_parser("register")
    register.add_argument("--name", required=True)
    register.add_argument("--version", required=True)
    register.add_argument("--artifact", type=Path, required=True)
    register.add_argument(
        "--metrics", type=Path, required=True, help="JSON report with a top-level metrics object"
    )
    register.add_argument("--minimum-pr-auc", type=float, default=0.0)
    promote = sub.add_parser("promote")
    promote.add_argument("--name", required=True)
    promote.add_argument("--version", required=True)
    promote.add_argument("--minimum-pr-auc", type=float, required=True)
    rollback = sub.add_parser("rollback")
    rollback.add_argument("--name", required=True)
    args = parser.parse_args()
    registry = LocalModelRegistry(get_settings().artifact_dir / "registry")
    if args.command == "register":
        payload = json.loads(args.metrics.read_text(encoding="utf-8"))
        path = registry.register(
            args.name,
            args.version,
            args.artifact,
            payload.get("metrics", payload),
            minimum_pr_auc=args.minimum_pr_auc,
        )
        print(path)
    elif args.command == "promote":
        registry.promote(args.name, args.version, minimum_pr_auc=args.minimum_pr_auc)
        print(f"Promoted {args.name}:{args.version}")
    else:
        print(f"Rolled back {args.name} to {registry.rollback(args.name)}")


if __name__ == "__main__":
    main()
