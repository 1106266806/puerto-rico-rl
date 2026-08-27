"""Resume Stage E from its local, gitignored pause-state pointer."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pause-state",
        type=Path,
        default=Path("runs/ppo_baseline/stage_e_limited_selfplay/pause_state.json"),
    )
    parser.add_argument("--additional-steps", type=int, default=None)
    args = parser.parse_args()

    if not args.pause_state.exists():
        raise FileNotFoundError(f"Stage E pause state does not exist: {args.pause_state}")
    payload = json.loads(args.pause_state.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("protocol") != "ppo_stage_e_pause_state_v1":
        raise ValueError("unsupported Stage E pause-state protocol")
    checkpoint = Path(str(payload["latest_safe_checkpoint"]))
    run_dir = Path(str(payload["run_dir"]))
    phase = str(payload["current_phase"])
    target = int(payload.get("target_global_step", 0))
    current = int(payload["global_step"])
    remaining = target - current if target > current else 0
    if args.additional_steps is not None:
        remaining = args.additional_steps
    if remaining <= 0:
        print("Stage E pause state has no remaining steps; nothing to resume.")
        return 0
    configured_pool_path = payload.get("pool_state")
    if configured_pool_path is None:
        configured_pool_path = payload.get("historical_pool_state")
    pool_candidates: list[Path] = []
    if configured_pool_path is not None:
        pool_candidates.append(Path(str(configured_pool_path)))
    pool_candidates.extend(
        (
            run_dir / "historical_pool.json",
            args.pause_state.parent / "historical_pool.json",
        )
    )
    pool_path = next(
        (candidate for candidate in pool_candidates if candidate.exists()),
        None,
    )
    command = [
        sys.executable,
        "scripts/train_stage_e.py",
        "--phase",
        phase,
        "--run-dir",
        str(run_dir),
        "--resume",
        str(checkpoint),
        "--additional-steps",
        str(remaining),
    ]
    if pool_path is not None:
        insertion = command.index("--additional-steps")
        command[insertion:insertion] = ["--pool-state", str(pool_path)]
    print("Resuming Stage E:", " ".join(command))
    completed = subprocess.run(command, check=False)
    return int(completed.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
