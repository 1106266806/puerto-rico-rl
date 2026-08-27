"""Resume Stage E.1 from its local pause-state pointer."""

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
        default=Path("runs/ppo_baseline/stage_e1_retention_repair/pause_state.json"),
    )
    parser.add_argument("--additional-steps", type=int, default=None)
    args = parser.parse_args()

    if not args.pause_state.exists():
        raise FileNotFoundError(f"E1 pause state does not exist: {args.pause_state}")
    payload = json.loads(args.pause_state.read_text(encoding="utf-8"))
    if not isinstance(payload, dict) or payload.get("protocol") != "ppo_stage_e1_pause_state_v1":
        raise ValueError("unsupported Stage E.1 pause-state protocol")
    checkpoint = Path(str(payload["latest_safe_checkpoint"]))
    run_dir = Path(str(payload["run_dir"]))
    current = int(payload.get("global_step", 0))
    target = int(payload.get("target_global_step", current))
    remaining = target - current if target > current else 0
    if args.additional_steps is not None:
        remaining = args.additional_steps
    if remaining <= 0:
        print("Stage E.1 pause state has no remaining steps; nothing to resume.")
        return 0
    command = [
        sys.executable,
        "scripts/train_stage_e1.py",
        "--run-dir",
        str(run_dir),
        "--resume",
        str(checkpoint),
        "--additional-steps",
        str(remaining),
    ]
    print("Resuming Stage E.1:", " ".join(command))
    completed = subprocess.run(command, check=False)
    return int(completed.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
