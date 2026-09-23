"""F20 G1 full-game smoke; formal dev/holdout scheduling follows after G1."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
for import_path in (ROOT / "src", ROOT):
    if str(import_path) not in sys.path:
        sys.path.insert(0, str(import_path))

from puerto_rico.rl.crossplay import PPOModelPolicy, play_assigned_game  # noqa: E402
from puerto_rico.rl.stage_f4_eval import F4_PROTOCOL_TEMPLATES  # noqa: E402
from scripts import train_stage_f20 as runner  # noqa: E402
from scripts.stage_f20 import balanced_assignments, focal_policy_map  # noqa: E402
from scripts.train_stage_f11 import _load_frozen_policies  # noqa: E402


def smoke(checkpoint: Path, seed: int = 0) -> dict[str, Any]:
    """Finish a frozen M4 game with a G1 checkpoint at the focal seat."""

    start = time.perf_counter()
    if not checkpoint.is_file():
        raise FileNotFoundError(checkpoint)
    source = runner._inputs()[1]
    model, _optimizer, _collector, _updater, config, _identity = runner._runtime(resume=checkpoint)
    frozen, _registry, _hashes, _pool = _load_frozen_policies(ROOT, source)
    policies = focal_policy_map(frozen, PPOModelPolicy(model, config.device))
    labels = balanced_assignments(F4_PROTOCOL_TEMPLATES["M4_ABC"], 0)[0]
    result = play_assigned_game(
        seed=seed, permutation_index=0, labels=labels, model_policies=policies
    )
    if len(result["players"]) != 4 or not result["ranking_groups"]:
        raise RuntimeError("F20 G1 full-game smoke has incomplete terminal result")
    return {
        "status": "PASS",
        "checkpoint_sha256": runner._sha256(checkpoint),
        "seed": seed,
        "labels": list(labels),
        "focal_rank": result["players"][0]["rank"],
        "rounds": result["rounds"],
        "decisions": result["episode_length"],
        "seconds": time.perf_counter() - start,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "dev", "holdout", "summarize"), default="smoke")
    parser.add_argument("--checkpoint", type=Path, default=runner.G1_ROOT / "g1_recovery.pt")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.mode != "smoke":
        raise RuntimeError("F20 formal evaluation is unavailable before G2 implementation")
    print(json.dumps(smoke(args.checkpoint, args.seed), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
