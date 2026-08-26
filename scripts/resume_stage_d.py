"""Resume a paused Stage D training segment from a recorded pause state."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def _load_state(path: Path) -> dict[str, Any]:
    state: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    required = ("stage_config", "phase", "run_dir", "resume_checkpoint", "additional_steps")
    missing = [key for key in required if key not in state]
    if missing:
        raise ValueError(f"pause state is missing fields: {', '.join(missing)}")
    additional_steps = int(state["additional_steps"])
    if additional_steps <= 0:
        raise ValueError("pause state additional_steps must be positive")
    return state


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state",
        type=Path,
        default=Path("runs/ppo_baseline/stage_d_curriculum/pause_state.json"),
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    state_path = args.state if args.state.is_absolute() else repo_root / args.state
    state = _load_state(state_path)
    checkpoint = Path(str(state["resume_checkpoint"]))
    if not checkpoint.is_absolute():
        checkpoint = repo_root / checkpoint
    if not checkpoint.exists():
        raise FileNotFoundError(f"pause checkpoint does not exist: {checkpoint}")
    run_dir = Path(str(state["run_dir"]))
    if not run_dir.is_absolute():
        run_dir = repo_root / run_dir
    stage_config = Path(str(state["stage_config"]))
    if not stage_config.is_absolute():
        stage_config = repo_root / stage_config
    command = [
        sys.executable,
        str(repo_root / "scripts" / "train_stage_d.py"),
        "--stage-config",
        str(stage_config),
        "--phase",
        str(state["phase"]),
        "--run-dir",
        str(run_dir),
        "--resume",
        str(checkpoint),
        "--additional-steps",
        str(int(state["additional_steps"])),
    ]
    environment = os.environ.copy()
    source = str(repo_root / "src")
    environment["PYTHONPATH"] = source + os.pathsep + environment.get("PYTHONPATH", "")
    print("Resuming Stage D from", checkpoint)
    print("Command:", " ".join(command))
    return subprocess.run(command, cwd=repo_root, env=environment, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
